"""Identities, metadata, AI settings and the versioned approval policy (admin)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from typing import List, Optional

from pydantic import BaseModel
from sqlmodel import Session, select

from ..audit import audit
from ..auth import Actor, current_user, hidden_idea_ids, require, works_with_ideas
from ..company import active_profile, as_dict, source
from ..departments import idea_departments
from ..secrets_store import company_credentials, delete_credential, load_credentials, save_credential
from ..rubric import active_rubric, save_rubric, versions as rubric_versions
from ..config import CRITERIA, DEMO_MODE, PLATFORM_TENANT_ID, SESSION_COOKIE, DEPARTMENTS, IDEA_TYPES, PROMPT_VERSION, RUBRIC_VERSION
from ..db import get_session
from ..evaluation.providers import PROVIDERS, resolve
from ..models import AppSetting, ApprovalPolicy, CompanyProfile, Decision, HistoryEvent, Idea, Role, Status, Tenant, User
from ..policy import active_policy, compute_route
from ..schemas import AISettingsIn, CompanyProfileIn, PolicyIn
from ..workflow import REASON_REQUIRED, TRANSITIONS
from .ideas import ai_defaults, get_setting

router = APIRouter(prefix="/api")


@router.get("/users")
def users(request: Request, session: Session = Depends(get_session)):
    """Seeded fictional demo identities for the user picker (no secrets, no real people).
    Open only in DEMO_MODE (the picker runs before anyone is signed in); otherwise sign-in is required."""
    if not DEMO_MODE or request.headers.get("x-user-id") or request.cookies.get(SESSION_COOKIE):
        # Signed-in callers (e.g. picking an owner) only ever see their own tenant's people.
        current_user(request, session)
        return [user_public(u) for u in session.exec(select(User).order_by(User.id)).all() if u.is_active]
    # Demo picker before sign-in: every demo identity, labelled with its tenant.
    tenants = {t.id: t for t in session.exec(select(Tenant)).all()}
    users = session.exec(select(User).order_by(User.id).execution_options(skip_tenant=True)).all()
    return [{**user_public(u), "tenant_name": tenants[u.tenant_id].name}
            for u in users if u.tenant_id in tenants and not u.password_hash
            and (tenants[u.tenant_id].is_demo or u.tenant_id == PLATFORM_TENANT_ID)]


def user_public(u: User) -> dict:
    """What other people may see about a user: never the password hash or sign-in details."""
    return {"id": u.id, "name": u.name, "department": u.department, "title": u.title, "roles": u.roles,
            "sme_area": u.sme_area, "tenant_id": u.tenant_id}


@router.get("/me")
def me(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    t = session.get(Tenant, user.tenant_id)
    return {**user.public(), "tenant_name": t.name if t else None, "tenant_is_demo": bool(t and t.is_demo)}


@router.get("/meta")
def meta(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    dp, dm = ai_defaults(session)
    p = active_policy(session)
    prof = as_dict(active_profile(session))
    return {
        "departments": idea_departments(session), "statuses": Status.ALL, "criteria": active_rubric(session)["criteria"],
        "rubric_version": active_rubric(session)["version"], "prompt_version": PROMPT_VERSION,
        "strategic_priorities": prof["strategic_priorities"], "profile_source": source(prof),
        "company": {"name": prof["name"], "industry": prof["industry"], "version": prof["version"]},
        "idea_types": IDEA_TYPES,
        "roles": Role.LABELS, "transitions": TRANSITIONS, "reason_required": sorted(REASON_REQUIRED),
        "policy": {"version": p.version, "threshold_inr": p.threshold_inr},
        "ai": _ai_view(session, dp, dm),
    }


def _ai_view(session: Session, dp: str, dm: Optional[str]) -> dict:
    creds = load_credentials(session)
    with company_credentials(session):
        providers = [{**x.info(), "key_hint": (creds.get(x.name) or {}).get("hint") if (creds.get(x.name) or {}).get("api_key") else None,
                      "base_url": (creds.get(x.name) or {}).get("base_url")} for x in PROVIDERS.values()]
        resolved = resolve(dp).name
    return {"default_provider": dp, "default_model": dm, "resolved_provider": resolved, "providers": providers}


class AIKeyIn(BaseModel):
    api_key: Optional[str] = None  # blank keeps the stored key (e.g. when only the base URL changes)
    base_url: Optional[str] = None


@router.put("/ai/keys/{provider}")
def put_ai_key(provider: str, body: AIKeyIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Store this company's own API key for a provider, encrypted. The key is never sent back."""
    require(user, Role.ADM, action="manage AI keys")
    p = PROVIDERS.get(provider)
    if not p or not p.key_env:
        raise HTTPException(404, "This provider does not take a key")
    key = (body.api_key or "").strip() or None
    if key is not None and not 8 <= len(key) <= 400:
        raise HTTPException(422, "That does not look like an API key")
    if key is None and not (load_credentials(session).get(provider) or {}).get("api_key"):
        raise HTTPException(422, "Enter the API key")
    base = (body.base_url or "").strip() or None
    if base and not base.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise HTTPException(422, "The base URL must start with https:// (or http://localhost for a local server)")
    save_credential(session, provider, key, base if provider == "openai" else None)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"API key for {p.label} {'updated' if key else 'kept'} (company key)")
    session.commit()
    return meta(user, session)


@router.delete("/ai/keys/{provider}")
def delete_ai_key(provider: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="manage AI keys")
    delete_credential(session, provider)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"Company API key for {provider} removed")
    session.commit()
    return meta(user, session)


class AITestIn(BaseModel):
    provider: str
    model: Optional[str] = None


class _Ping(BaseModel):
    ok: bool


@router.post("/ai/test")
def test_ai(body: AITestIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """One tiny call to check the key and model work. Returns the provider's error text on failure."""
    require(user, Role.ADM, action="test the AI connection")
    p = PROVIDERS.get(body.provider)
    if not p:
        raise HTTPException(404, "Unknown provider")
    if p.name == "offline":
        return {"ok": True, "detail": "The offline rubric needs no key."}
    with company_credentials(session):
        try:
            r = p.generate("You are a connectivity check.", 'Return {"ok": true}.', _Ping, body.model)
            return {"ok": bool(r.ok), "detail": f"{p.label} answered using {p.model(body.model)}."}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": f"{type(e).__name__}: {str(e)[:300]}"}


class RubricItem(BaseModel):
    key: Optional[str] = None
    label: str
    weight: float
    description: Optional[str] = None


class RubricIn(BaseModel):
    criteria: List[RubricItem]
    note: Optional[str] = None


@router.get("/rubric")
def get_rubric(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    vs = rubric_versions(session)
    return {"active": vs[-1], "versions": vs}


@router.put("/rubric")
def put_rubric(body: RubricIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """New rubric version: weights must total 100. Only new and re-run evaluations use it."""
    require(user, Role.ADM, action="change the scoring criteria")
    try:
        v = save_rubric(session, [c.model_dump() for c in body.criteria], user.name, body.note)
    except ValueError as e:
        raise HTTPException(422, str(e))
    audit(session, "settings_changed", user.name, actor_id=user.id,
          note=f"Scoring {v['version']}: " + ", ".join(f"{c['label']} {c['weight']:g}%" for c in v["criteria"]))
    session.commit()
    return get_rubric(user, session)


@router.put("/ai/settings")
def set_ai_settings(body: AISettingsIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="change the AI settings")
    if body.provider != "auto" and body.provider not in PROVIDERS:
        raise HTTPException(400, f"Unknown provider {body.provider}")
    for k, v in (("llm_provider", body.provider), ("llm_model", body.model or None)):
        s = get_setting(session, k) or AppSetting(key=k)
        s.value = v
        session.add(s)
    audit(session, "settings_changed", user.name, actor_id=user.id,
          note=f"Default AI provider set to {body.provider}{' / ' + body.model if body.model else ''}")
    session.commit()
    return meta(user, session)


def _policy_view(session: Session) -> dict:
    versions = session.exec(select(ApprovalPolicy).order_by(ApprovalPolicy.version.desc())).all()
    pending = session.exec(select(Idea).where(Idea.status.in_(
        [Status.SUBMITTED, Status.UNDER_REVIEW, Status.DECISION_PENDING, Status.PARKED]))).all()
    return {
        "active": versions[0] if versions else active_policy(session),
        "versions": versions,
        "pending_routes": [{"idea_id": i.id, "status": i.status, **{k: v for k, v in compute_route(session, i).items()
                                                                     if k in ("route", "label", "policy_version",
                                                                              "route_outdated")}}
                           for i in pending if i.visibility != "sensitive"],
        "decisions": [{"idea_id": d.idea_id, "outcome": d.outcome, "policy_version": d.policy_version,
                       "route": d.route, "actor": d.actor_name, "at": d.created_at}
                      for d in session.exec(select(Decision).order_by(Decision.id.desc())).all()],
    }


@router.get("/policy")
def get_policy(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    return _policy_view(session)


@router.put("/policy")
def update_policy(body: PolicyIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """New immutable policy version. Ideas already routed keep their route until a reviewer re-routes
    them explicitly (D-03); ideas not yet routed follow the new version; past decisions keep theirs."""
    require(user, Role.ADM, action="change the approval policy")
    cur = active_policy(session)
    p = ApprovalPolicy(version=cur.version + 1, threshold_inr=body.threshold_inr, note=body.note, created_by=user.name)
    session.add(p)
    audit(session, "policy_changed", user.name, actor_id=user.id,
          note=f"Approval threshold INR {cur.threshold_inr:,.0f} (v{cur.version}) -> INR {body.threshold_inr:,.0f} "
               f"(v{p.version}). Pending routes recomputed; past decisions unchanged."
               + (f" {body.note}" if body.note else ""))
    session.commit()
    return _policy_view(session)


@router.get("/audit")
def audit_log(limit: int = 200, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Recent audit events across the portfolio (system events plus permitted ideas)."""
    require(user, Role.ADM, Role.REV, Role.DEP, Role.LDR, action="view the audit log")
    stmt = select(HistoryEvent).order_by(HistoryEvent.id.desc())
    if not works_with_ideas(user):  # administrator-only: workspace events, never idea activity
        return session.exec(stmt.where(HistoryEvent.idea_id.is_(None)).limit(limit)).all()
    hidden = hidden_idea_ids(session, user)
    rows = session.exec(stmt.limit(limit * 2)).all()
    return [r for r in rows if r.idea_id not in hidden][:limit]


@router.get("/company-profile")
def get_company_profile(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """The company context every evaluation uses (readable by everyone, so contributors see it)."""
    versions = session.exec(select(CompanyProfile).order_by(CompanyProfile.version.desc())).all() \
        or [active_profile(session)]
    return {"active": as_dict(versions[0]),
            "versions": [{"version": v.version, "note": v.note, "created_by": v.created_by, "created_at": v.created_at}
                         for v in versions]}


@router.put("/company-profile")
def update_company_profile(body: CompanyProfileIn, user: Actor = Depends(current_user),
                           session: Session = Depends(get_session)):
    """New immutable profile version. New and re-run evaluations use it; earlier ones keep their version."""
    require(user, Role.ADM, action="change the company profile")
    cur = active_profile(session)
    pris, used = [], set()
    for n, pr in enumerate(body.strategic_priorities, start=1):
        pid = pr.id if pr.id and pr.id not in used else None
        while pid is None or pid in used:  # keep ids stable; give new priorities the next free id
            pid = f"priority-{n:02d}"
            n += 1
        used.add(pid)
        pris.append({"id": pid, "label": pr.label.strip(), "detail": (pr.detail or "").strip() or None})
    p = CompanyProfile(version=cur.version + 1, name=body.name.strip(), industry=body.industry.strip(),
                       about=body.about.strip(), domains=[d.strip() for d in body.domains if d.strip()],
                       products_services=[x.model_dump() for x in body.products_services],
                       clients_markets=body.clients_markets, strategic_priorities=pris,
                       constraints=body.constraints, note=body.note, created_by=user.name)
    session.add(p)
    audit(session, "profile_changed", user.name, actor_id=user.id,
          note=f"Company profile v{cur.version} -> v{p.version}. New and re-run evaluations use v{p.version}; "
               f"earlier evaluations keep the version they used." + (f" {body.note}" if body.note else ""))
    session.commit()
    return get_company_profile(user, session)
