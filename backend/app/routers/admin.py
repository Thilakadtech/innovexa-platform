"""Identities, metadata, AI settings and the versioned approval policy (admin)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
import secrets
from typing import List, Literal, Optional

from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..audit import audit
from ..auth import Actor, current_user, hidden_idea_ids, require, works_with_ideas
from ..company import active_profile, as_dict, source
from ..departments import idea_departments
from ..secrets_store import (company_credentials, current_models, delete_credential, list_models, load_credentials,
                             save_credential, save_models)
from .. import programme as _prog
from ..rubric import active_rubric, save_rubric, versions as rubric_versions
from ..config import CRITERIA, DEMO_MODE, PLATFORM_TENANT_ID, SESSION_COOKIE, DEPARTMENTS, IDEA_TYPES, PROMPT_VERSION, RUBRIC_VERSION
from ..db import get_session
from ..evaluation.providers import LOCAL_PREFIXES, PROVIDERS, ProviderError, find, from_entry, resolve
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
            "sme_area": u.sme_area, "tenant_id": u.tenant_id, "manager_id": u.manager_id}


@router.get("/me")
def me(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    t = session.get(Tenant, user.tenant_id)
    return {**user.public(), "tenant_name": t.name if t else None, "tenant_is_demo": bool(t and t.is_demo),
            "tenant_status": t.status if t else None,
            "is_manager": bool(session.exec(select(User.id).where(User.manager_id == user.id, User.is_active == True)  # noqa: E712
                                            ).first()),
            "is_panel": any(_prog.is_panel(p, user.id) for p in _prog.programmes(session)),
            "programmes_open": [{"key": p.key, "name": p.name} for p in _prog.open_programmes(session)],
            "programmes_enabled": _prog.enabled()}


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


def _ai_view(session: Session, dp: Optional[str] = None, dm: Optional[str] = None) -> dict:
    """Built-in providers plus the admin-added model entries (company and platform-shared). Never any key."""
    if dp is None:
        dp, dm = ai_defaults(session)
    creds = load_credentials(session)
    with company_credentials(session):
        builtins = [{**x.info(), "key_hint": (creds.get(x.name) or {}).get("hint") if (creds.get(x.name) or {}).get("api_key") else None,
                     "base_url": (creds.get(x.name) or {}).get("base_url")} for x in PROVIDERS.values()]
        models = current_models()
        entries = [{**from_entry(e).info(), "kind": e.get("kind") or "openai", "base_url": e.get("base_url"),
                    "model": e.get("model"), "max_input_tokens": e.get("max_input_tokens"), "scope": e.get("scope"), "key_hint": e.get("hint") if e.get("api_key") else None}
                   for e in models.values()]
        try:
            resolved = resolve(dp).name
        except ProviderError:
            resolved = resolve("auto").name
    return {"default_provider": dp, "default_model": dm, "resolved_provider": resolved,
            "providers": builtins + entries}


def _ai_admin(user: Actor, action: str) -> None:
    """Company administrators manage their company's models; platform operators manage the shared catalog."""
    require(user, Role.ADM, Role.PLT, action=action)


def _check_base_url(user: Actor, base: Optional[str]) -> Optional[str]:
    base = (base or "").strip().rstrip("/") or None
    if not base:
        return None
    local = base.startswith(LOCAL_PREFIXES)
    if not (base.startswith("https://") or local):
        raise HTTPException(422, "The endpoint must start with https://")
    if local and not (DEMO_MODE or user.has(Role.PLT)):
        # A company admin pointing the shared server at its own internal addresses is not allowed (SSRF).
        raise HTTPException(422, "Local endpoints (localhost) can only be set by the platform operator")
    from ..evaluation.providers import normalize_base_url
    return normalize_base_url(base)


def _check_key(key: Optional[str]) -> Optional[str]:
    key = (key or "").strip() or None
    if key is not None and not 8 <= len(key) <= 400:
        raise HTTPException(422, "That does not look like an API key")
    return key


@router.get("/ai/view")
def ai_view(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    _ai_admin(user, "view AI settings")
    return {"ai": _ai_view(session)}


class AIKeyIn(BaseModel):
    api_key: Optional[str] = None  # blank keeps the stored key (e.g. when only the base URL changes)
    base_url: Optional[str] = None


@router.put("/ai/keys/{provider}")
def put_ai_key(provider: str, body: AIKeyIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Store this company's own API key for a built-in provider, encrypted. The key is never sent back."""
    _ai_admin(user, "manage AI keys")
    p = PROVIDERS.get(provider)
    if not p or not p.key_env:
        raise HTTPException(404, "This provider does not take a key")
    key = _check_key(body.api_key)
    if key is None and not (load_credentials(session).get(provider) or {}).get("api_key"):
        raise HTTPException(422, "Enter the API key")
    base = _check_base_url(user, body.base_url)
    save_credential(session, provider, key, base if provider == "openai" else None)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"API key for {p.label} {'updated' if key else 'kept'} (company key)")
    session.commit()
    return {"ai": _ai_view(session)}


@router.delete("/ai/keys/{provider}")
def delete_ai_key(provider: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    _ai_admin(user, "manage AI keys")
    delete_credential(session, provider)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"Company API key for {provider} removed")
    session.commit()
    return {"ai": _ai_view(session)}


class RevealIn(BaseModel):
    password: Optional[str] = Field(default=None, max_length=200)  # accounts that sign in with a password
    confirm: bool = False  # password-less demo identities (DEMO_MODE only) confirm instead


_reveal_failures: dict[str, list] = {}


@router.post("/ai/keys/{cred_id}/reveal")
def reveal_ai_key(cred_id: str, body: RevealIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Show a stored API key to an administrator of the company that owns it, after re-verification:
    the admin's own password, or in DEMO_MODE an explicit confirmation for password-less demo identities.
    Platform-shared keys are never revealed to companies (they are not in the company's own rows).
    Every reveal and every failed attempt is written to the audit log."""
    import time
    from ..security import verify_password
    _ai_admin(user, "view API keys")
    me = session.get(User, user.id)
    now = time.time()
    fails = [t for t in _reveal_failures.get(user.id, []) if now - t < 900]
    if len(fails) >= 5:
        raise HTTPException(429, "Too many wrong passwords. Try again in 15 minutes.")
    if me and me.password_hash:
        if not verify_password(body.password or "", me.password_hash):
            _reveal_failures[user.id] = fails + [now]
            audit(session, "access", user.name, actor_id=user.id, note=f"API key reveal refused (wrong password): {cred_id}")
            session.commit()
            raise HTTPException(403, "Wrong password")
    elif not (DEMO_MODE and body.confirm):
        raise HTTPException(403, "Confirm that you want to see this key")
    c = load_credentials(session).get(cred_id) or {}
    if not c.get("api_key"):
        raise HTTPException(404, "No stored key for this model")
    _reveal_failures.pop(user.id, None)
    audit(session, "access", user.name, actor_id=user.id, note=f"API key revealed: {cred_id} (ending {c.get('hint')})")
    session.commit()
    return {"api_key": c["api_key"]}


class ModelIn(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    kind: Literal["openai", "gemini", "anthropic"] = "openai"
    base_url: Optional[str] = Field(default=None, max_length=300)
    model: str = Field(min_length=1, max_length=120)
    api_key: Optional[str] = Field(default=None, max_length=400)  # blank on edit keeps the stored key
    # Largest request the plan accepts (e.g. Groq free tier: tokens per minute). Blank = learn from the provider.
    max_input_tokens: Optional[int] = Field(default=None, ge=1500, le=2_000_000)


@router.post("/ai/models", status_code=201)
def add_model(body: ModelIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Add a model entry, e.g. Groq, xAI Grok, DeepSeek or Mistral (OpenAI-compatible) with its own key."""
    _ai_admin(user, "add AI models")
    entries = list_models(session)
    if len(entries) >= 30:
        raise HTTPException(422, "Up to 30 models")
    base = _check_base_url(user, body.base_url)
    if body.kind == "openai" and not base:
        raise HTTPException(422, "Enter the endpoint URL")
    key = _check_key(body.api_key)
    if not key and not (base or "").startswith(LOCAL_PREFIXES):
        raise HTTPException(422, "Enter the API key")
    e = {"id": "m-" + secrets.token_hex(4), "label": body.label.strip(), "kind": body.kind,
         "base_url": base if body.kind == "openai" else None, "model": body.model.strip(),
         "max_input_tokens": body.max_input_tokens}
    save_models(session, entries + [e])
    if key:
        save_credential(session, e["id"], key, None)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"AI model added: {e['label']} ({e['model']})")
    session.commit()
    return {"ai": _ai_view(session), "id": e["id"]}


@router.put("/ai/models/{model_id}")
def edit_model(model_id: str, body: ModelIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    _ai_admin(user, "edit AI models")
    entries = list_models(session)
    e = next((x for x in entries if x["id"] == model_id), None)
    if not e:
        raise HTTPException(404, "Model not found")
    base = _check_base_url(user, body.base_url)
    if body.kind == "openai" and not base:
        raise HTTPException(422, "Enter the endpoint URL")
    key = _check_key(body.api_key)
    e.update(label=body.label.strip(), kind=body.kind, base_url=base if body.kind == "openai" else None, model=body.model.strip(),
             max_input_tokens=body.max_input_tokens)
    save_models(session, entries)
    if key:
        save_credential(session, model_id, key, None)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"AI model changed: {e['label']} ({e['model']})"
          + ("; key replaced" if key else ""))
    session.commit()
    return {"ai": _ai_view(session)}


@router.delete("/ai/models/{model_id}")
def delete_model(model_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Remove a model entry and its key. If it was the default, the default goes back to Automatic."""
    _ai_admin(user, "remove AI models")
    entries = list_models(session)
    e = next((x for x in entries if x["id"] == model_id), None)
    if not e:
        raise HTTPException(404, "Model not found")
    save_models(session, [x for x in entries if x["id"] != model_id])
    delete_credential(session, model_id)
    d = get_setting(session, "llm_provider")
    if d and d.value == model_id:
        d.value = "auto"
        session.add(d)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"AI model removed: {e['label']}")
    session.commit()
    return {"ai": _ai_view(session)}


class DiscoverIn(BaseModel):
    kind: Literal["openai", "gemini", "anthropic"] = "openai"
    base_url: Optional[str] = Field(default=None, max_length=300)
    api_key: Optional[str] = Field(default=None, max_length=400)
    model_id: Optional[str] = None  # an existing entry: use its stored key when none is typed


@router.post("/ai/models/discover")
def discover_models(body: DiscoverIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """List the model ids an endpoint offers (GET /models), so admins pick instead of typing."""
    _ai_admin(user, "look up AI models")
    base = _check_base_url(user, body.base_url)
    key = _check_key(body.api_key)
    if not key and body.model_id:
        key = (load_credentials(session).get(body.model_id) or {}).get("api_key")
    if not key and body.kind != "openai":
        raise HTTPException(422, "Enter the API key")
    try:
        if body.kind == "openai":
            import openai
            client = openai.OpenAI(api_key=key or "local", base_url=base, timeout=15, max_retries=0)
            ids = [m.id for m in client.models.list()]
        elif body.kind == "anthropic":
            import anthropic
            ids = [m.id for m in anthropic.Anthropic(api_key=key, timeout=15, max_retries=0).models.list(limit=100)]
        else:
            from google import genai
            ids = [m.name.removeprefix("models/") for m in genai.Client(api_key=key).models.list()]
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "models": [], "detail": f"{type(e).__name__}: {str(e)[:200]}"}
    return {"ok": True, "models": sorted(set(ids))[:300], "detail": f"{len(ids)} models found"}


class AITestIn(BaseModel):
    provider: str
    model: Optional[str] = None


class _Ping(BaseModel):
    ok: bool


@router.post("/ai/test")
def test_ai(body: AITestIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """One tiny call to check the key and model work. Returns the provider's error text on failure."""
    _ai_admin(user, "test the AI connection")
    with company_credentials(session):
        p = find(body.provider)
        if not p:
            raise HTTPException(404, "Unknown provider")
        if p.name == "offline":
            return {"ok": True, "detail": "The offline rubric needs no key."}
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
    # Programme rubrics (prog-<key>-v<n>), so assessments scored with them can show their criteria and weights.
    pv = [_prog.find_rubric(session, _prog.rubric_id(p)) for p in _prog.all_rows(session)]
    return {"active": vs[-1], "versions": vs, "programme_versions": [v for v in pv if v]}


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
    if body.provider != "auto":
        with company_credentials(session):
            if not find(body.provider):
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
