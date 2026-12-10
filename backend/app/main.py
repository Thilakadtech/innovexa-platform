"""Innovexa backend: one FastAPI app (modular monolith).

Feature packages written alongside the core (backend/overlap, backend/delivery) are
mounted here if present, sharing the same database engine, session and identity.
"""
import importlib
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session

from .audit import audit
from .auth import Actor, current_user, hidden_idea_ids
from .config import AI_STALE_PENDING_MINUTES, APP_NAME, CORS_ORIGINS, DATABASE_URL, DEMO_MODE, SESSION_COOKIE, SEED_MODE
from .db import engine, get_session
from .migrate import migrate
from .models import Role
from .routers import admin, assessment, auth as auth_routes, files as file_routes, ideas, platform, problems, programme, tenant_admin
from .seed import seed

log = logging.getLogger("innovexa")
loaded: dict = {}


def seed_demo_links(s: Session) -> None:
    """Demo: the staging trio was linked (not merged) by the triage reviewer; credit is kept on each idea."""
    from overlap.store import IdeaLink
    for a, b in (("IDEA-001", "IDEA-002"), ("IDEA-001", "IDEA-003")):
        s.add(IdeaLink(source_id=a, target_id=b, kind="related", created_by="Anita Desai", confirmed_by="Anita Desai",
                       relation="same_problem", note="Same staging-contention problem, different approaches (demo seed)"))
    s.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    migrate(engine, DATABASE_URL)
    with Session(engine) as s:
        inserted = seed(s, SEED_MODE)
        if inserted and SEED_MODE == "demo":
            if "delivery" in loaded:
                loaded["delivery"].seed(s)
            if "overlap" in loaded:
                seed_demo_links(s)
    from .demo_dataset import apply_demo_dataset
    apply_demo_dataset(engine)  # once per dataset version; demo company only (see app/demo_dataset.py)
    with Session(engine) as s:
        from .seed import ensure_platform
        ensure_platform(s, demo_identity=DEMO_MODE)
    from .evaluation.service import sweep_stale_pending
    with Session(engine) as s:  # system session across all tenants; each event keeps its evaluation's tenant
        if n := sweep_stale_pending(s, AI_STALE_PENDING_MINUTES):
            log.warning("Marked %s interrupted AI evaluation(s) as failed", n)
    if DEMO_MODE:
        log.warning("DEMO_MODE is on: identities come from the X-User-Id header and are NOT authenticated.")
    yield


app = FastAPI(title=APP_NAME, version="0.3.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def csrf_guard(request, call_next):
    """Cookie-authenticated writes must carry X-Requested-With, which a cross-site form cannot send
    and a cross-origin script cannot send without passing the CORS allow-list."""
    if (request.method in ("POST", "PUT", "PATCH", "DELETE") and request.cookies.get(SESSION_COOKIE)
            and not request.headers.get("x-requested-with")):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Missing X-Requested-With header"}, status_code=403)
    return await call_next(request)


app.include_router(auth_routes.router)
app.include_router(admin.router)
app.include_router(tenant_admin.router)
app.include_router(platform.router)
app.include_router(file_routes.router)  # before ideas so /ideas/draft is not read as an idea id
app.include_router(ideas.router)
app.include_router(assessment.router)
app.include_router(problems.router)
app.include_router(programme.router)


def on_merged(session: Session, user: Actor, new_id: str, source_ids: list[str], bg) -> None:
    """A merged idea enters the normal flow: revision 1, a 'submitted' history event and an AI evaluation.
    It is sensitive if any source was, and every source's grants carry over."""
    from sqlmodel import select
    from .auth import grant
    from .models import Idea, IdeaAccess, IdeaRevision, Status
    from .routers.ideas import schedule_evaluation
    idea = session.get(Idea, new_id)
    sources = [session.get(Idea, i) for i in source_ids]
    sensitive = any((s.visibility or "normal") == "sensitive" for s in sources if s)
    idea.visibility = "sensitive" if sensitive else "normal"
    idea.details = {"merged_from": source_ids}
    fields = dict(title=idea.title, department=idea.department, description=idea.description,
                  expected_impact=idea.expected_impact, details=idea.details)
    session.add(idea)
    session.add(IdeaRevision(idea_id=new_id, revision=1, author=user.name,
                             change_note=f"Merged from {', '.join(source_ids)}", **fields))
    audit(session, "submitted", user.name, actor_id=user.id, idea_id=new_id, revision=1, to_status=Status.SUBMITTED,
          note=f"Merged from {', '.join(source_ids)}; contributors credited: {idea.submitter}")
    if sensitive:
        for s in sources:
            if s and s.submitter_id:
                grant(session, new_id, s.submitter_id, f"contributor via {s.id}")
            for g in session.exec(select(IdeaAccess).where(IdeaAccess.idea_id == s.id)).all():
                grant(session, new_id, g.user_id, g.reason or f"access via {s.id}")
        grant(session, new_id, user.id, "merged by reviewer")
    session.commit()
    session.refresh(idea)
    schedule_evaluation(session, bg, idea)


def overlap_viewer(user: Actor = Depends(current_user)):
    """The overlap package's view of the caller: core roles and sensitive-idea filtering."""
    import overlap

    class AppViewer(overlap.Viewer):
        name = user.name
        can_confirm = user.has(Role.REV)

        def hidden_ids(self, session):
            return hidden_idea_ids(session, user)

        def audit(self, session, idea_id, note):
            audit(session, "link", user.name, actor_id=user.id, idea_id=idea_id, note=note)

        def on_merged(self, session, new_id, source_ids, bg):
            on_merged(session, user, new_id, source_ids, bg)

    return AppViewer()


def tenant_session(user: Actor = Depends(current_user), session: Session = Depends(get_session)) -> Session:
    """Feature packages get the request session already bound to the caller's tenant
    (current_user shares this session and binds it), so every one of their queries is tenant-scoped."""
    return session


# Optional feature modules: (package, url prefix)
FEATURES = [("overlap", "/api/overlap"), ("delivery", "/api/delivery")]
for pkg, prefix in FEATURES:
    try:
        mod = importlib.import_module(pkg)
    except ModuleNotFoundError as e:
        if e.name != pkg:
            raise
        continue
    if hasattr(mod, "get_session") and mod.get_session is not get_session:
        app.dependency_overrides[mod.get_session] = tenant_session
    if hasattr(mod, "get_viewer"):
        app.dependency_overrides[mod.get_viewer] = overlap_viewer
    app.include_router(mod.router, prefix=prefix)
    loaded[pkg] = mod


@app.get("/api/health")
def health():
    return {"ok": True, "name": APP_NAME, "version": app.version, "demo_mode": DEMO_MODE, "features": sorted(loaded)}
