"""FastAPI routes, mounted by the main app at /api/overlap.

The main app must override `get_session`:
    app.dependency_overrides[overlap.get_session] = <app's session dependency>
"""
from __future__ import annotations

from typing import Iterator, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from . import service
from .providers import ProviderError

router = APIRouter(tags=["overlap"])


def get_session() -> Iterator[Session]:  # pragma: no cover - replaced by the main app
    raise RuntimeError("Override overlap.get_session with the app's session dependency")
    yield


class Viewer:
    """Who is calling, as seen by this package. Stand-alone default: everything visible, everyone may link.
    The main app overrides `get_viewer` to apply its server-side roles and record-level access."""
    name: Optional[str] = None
    can_confirm: bool = True  # reviewer: may merge and confirm links

    def hidden_ids(self, session: Session) -> set[str]:
        return set()

    def audit(self, session: Session, idea_id: str, note: str) -> None:
        pass

    def on_merged(self, session: Session, new_id: str, source_ids: list[str], bg: BackgroundTasks) -> None:
        """Hook for the main app: give the merged idea its revision, history and AI evaluation."""
        pass


def get_viewer() -> Viewer:
    return Viewer()


def _guard(session: Session, viewer: Viewer, ids: list[str]) -> set[str]:
    hidden = viewer.hidden_ids(session)
    for i in ids:
        if i in hidden:
            raise HTTPException(status_code=404, detail=f"Idea {i} not found")
    return hidden


def _reviewer(viewer: Viewer) -> None:
    if not viewer.can_confirm:
        raise HTTPException(status_code=403, detail="Only a reviewer can merge ideas or confirm links")


class IdeaFields(BaseModel):
    title: str
    department: str = ""
    description: str
    expected_impact: str = ""
    exclude_id: Optional[str] = None
    # Optional structured fields (problem, solution, affected_people, target_customer).
    details: Optional[dict] = None


class IdeaIds(BaseModel):
    idea_ids: list[str] = Field(min_length=2)


class MergeRequest(IdeaIds):
    title: str
    department: str
    description: str
    expected_impact: str
    merged_by: Optional[str] = None


class LinkRequest(BaseModel):
    source_id: str
    target_id: str
    note: Optional[str] = None
    created_by: Optional[str] = None


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except service.OverlapError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ProviderError as e:
        raise HTTPException(status_code=502, detail=f"AI provider error: {e}")


@router.get("/config")
def config(session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    s = service.settings_for(session)
    return {"embedding_provider": s.resolved_embed_provider(), "llm_provider": s.resolved_llm_provider(),
            "thresholds": s.thresholds().__dict__}


@router.get("/status")
def status(session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    """Which engine compares ideas, and a live one-line test of it: lets anyone confirm the server's
    Gemini (or OpenAI) key really works. Sends only a fixed test sentence, never idea text."""
    s = service.settings_for(session)
    provider = s.resolved_embed_provider()
    out = {"embedding_provider": provider, "model": None, "ok": True, "error": None,
           "thresholds": s.thresholds().__dict__}
    if provider == "local":
        out["model"] = "offline word matching (no embedding key configured)"
        return out
    try:
        embedder = service.get_embedder(s)
        out["model"] = embedder.model
        vec = embedder.embed_many(["Innovexa embedding connectivity check."])
        out["dimensions"] = len(vec[0]) if vec else 0
    except Exception as e:  # report, don't raise: this endpoint exists to show the failure
        out.update(ok=False, error=str(e)[:300])
    return out


@router.post("/check")
def check(body: IdeaFields, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    """Pre-submission check: up to three permitted similar ideas for a draft that is not saved yet."""
    return {"matches": _run(service.find_similar, session, body.title, body.department, body.description,
                            body.expected_impact, exclude_id=body.exclude_id, hidden=viewer.hidden_ids(session),
                            details=body.details)}


@router.get("/ideas/{idea_id}/similar")
def similar(idea_id: str, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    hidden = _guard(session, viewer, [idea_id])
    return {"idea_id": idea_id, "matches": _run(service.similar_to_idea, session, idea_id, hidden=hidden)}


@router.get("/clusters")
def clusters(session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    return _run(service.clusters, session, hidden=viewer.hidden_ids(session))


@router.post("/explain")
def explain(body: IdeaIds, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    _guard(session, viewer, body.idea_ids)
    return _run(service.explain, session, body.idea_ids)


@router.post("/merge/preview")
def merge_preview(body: IdeaIds, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    _guard(session, viewer, body.idea_ids)
    return _run(service.merge_preview, session, body.idea_ids)


@router.post("/merge")
def merge(body: MergeRequest, bg: BackgroundTasks, session: Session = Depends(get_session),
          viewer: Viewer = Depends(get_viewer)):
    """Non-destructive consolidation (P1 in the PRD, kept as a secondary reviewer action)."""
    _guard(session, viewer, body.idea_ids)
    _reviewer(viewer)
    out = _run(service.merge, session, body.idea_ids, title=body.title, department=body.department,
               description=body.description, expected_impact=body.expected_impact,
               merged_by=viewer.name or body.merged_by)
    for i in body.idea_ids:
        viewer.audit(session, i, f"Merged into {out['merged_idea_id']} (source kept, contributors credited)")
    viewer.audit(session, out["merged_idea_id"], f"Created by merging {', '.join(body.idea_ids)}")
    session.commit()
    viewer.on_merged(session, out["merged_idea_id"], body.idea_ids, bg)
    return out


@router.post("/links")
def create_link(body: LinkRequest, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    """Anyone may request a link between permitted ideas; a reviewer's request (or confirmation) makes it confirmed."""
    _guard(session, viewer, [body.source_id, body.target_id])
    row = _run(service.link, session, body.source_id, body.target_id, body.note, viewer.name or body.created_by,
               confirmed=viewer.can_confirm)
    state = "confirmed" if row.confirmed_by else "requested (awaiting reviewer confirmation)"
    for i in (body.source_id, body.target_id):
        viewer.audit(session, i, f"Link {body.source_id} <-> {body.target_id} {state}"
                                 + (f": {body.note}" if body.note else ""))
    session.commit()
    return {"link_id": row.id, "source_id": row.source_id, "target_id": row.target_id, "similarity": row.similarity,
            "status": "confirmed" if row.confirmed_by else "requested"}


@router.post("/links/{link_id}/confirm")
def confirm_link(link_id: int, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    _reviewer(viewer)
    row = _run(service.confirm_link, session, link_id, viewer.name or "reviewer")
    _guard(session, viewer, [row.source_id, row.target_id])
    for i in (row.source_id, row.target_id):
        viewer.audit(session, i, f"Link {row.source_id} <-> {row.target_id} confirmed")
    session.commit()
    return {"link_id": row.id, "status": "confirmed"}


@router.delete("/links/{link_id}")
def delete_link(link_id: int, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    _reviewer(viewer)
    row = _run(service.unlink, session, link_id)
    if row is not None:
        for i in (row[0], row[1]):
            viewer.audit(session, i, f"Link {row[0]} <-> {row[1]} removed")
        session.commit()
    return {"deleted": link_id}


@router.get("/ideas/{idea_id}/links")
def idea_links(idea_id: str, session: Session = Depends(get_session), viewer: Viewer = Depends(get_viewer)):
    hidden = _guard(session, viewer, [idea_id])
    out = _run(service.links_view, session, idea_id)
    out["related"] = [x for x in out["related"] if x["idea_id"] not in hidden]
    out["merged_from"] = [x for x in out["merged_from"] if x["idea_id"] not in hidden]
    if out["merged_into"] and out["merged_into"]["idea_id"] in hidden:
        out["merged_into"] = None
    return out

