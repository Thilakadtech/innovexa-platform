"""Company Admin: people, roles, invitations, setup checklist and launch (onboarding spec sections 4, 5, 7, 11).

Everything here is scoped to the caller's own tenant by the isolation hooks; tenant ids never come
from the browser. Users are never deleted: suspension keeps history and authorship (spec section 7).
Administration grants no access to ideas by itself (roles are checked per action elsewhere).
"""
from __future__ import annotations

import re
import secrets
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..audit import audit
from ..auth import Actor, current_user, require
from ..company import active_profile, is_demo_tenant
from ..config import INVITE_DAYS
from ..departments import idea_departments, save_departments, stored_departments, user_departments
from ..db import get_session
from ..models import AuthSession, Role, Tenant, User, utcnow
from ..policy import active_policy
from ..security import new_token, token_hash

router = APIRouter(prefix="/api/tenant")
ROLES = [Role.EMP, Role.REV, Role.SME, Role.DEP, Role.LDR, Role.OWN, Role.ADM]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PersonIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=320)
    department: str
    title: str = Field(default="", max_length=120)
    roles: list[str] = Field(default_factory=lambda: [Role.EMP])
    sme_area: Optional[str] = Field(default=None, max_length=40)
    manager_id: Optional[str] = None  # reporting manager: reviews and approves this person's ideas


class PersonUpdate(BaseModel):
    department: str
    title: str = Field(default="", max_length=120)
    roles: list[str]
    sme_area: Optional[str] = Field(default=None, max_length=40)
    manager_id: Optional[str] = None  # applied only when sent; null clears it


def _status(u: User) -> str:
    if not u.is_active:
        return "suspended"
    if u.password_hash:
        return "active"
    if u.invite_token_hash:
        exp = u.invite_expires_at.replace(tzinfo=None) if u.invite_expires_at else None
        return "invited" if exp and exp > utcnow().replace(tzinfo=None) else "invite_expired"
    return "demo"  # demo identity (no password, picker only)


def person_view(u: User, names: Optional[dict] = None) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "department": u.department, "title": u.title,
            "roles": u.roles, "sme_area": u.sme_area, "status": _status(u),
            "manager_id": u.manager_id, "manager_name": (names or {}).get(u.manager_id) if u.manager_id else None,
            "invite_expires_at": u.invite_expires_at if u.invite_token_hash else None}


def _names(session: Session) -> dict:
    return {u.id: u.name for u in session.exec(select(User)).all()}


def _check_manager(session: Session, person_id: Optional[str], manager_id: Optional[str]) -> Optional[str]:
    """Same company (tenant filter), active, not the person themselves, and no reporting loop."""
    if not manager_id:
        return None
    m = session.get(User, manager_id)
    if not m or not m.is_active:
        raise HTTPException(422, "Choose an active person in your company as the reporting manager")
    if Role.ADM in (m.roles or []) and not (set(m.roles or []) - {Role.ADM}):
        raise HTTPException(422, "An administrator-only account cannot be a reporting manager")
    seen, cur = {person_id}, m
    while cur is not None:
        if cur.id in seen:
            raise HTTPException(422, "A person cannot report to themselves, directly or through others")
        seen.add(cur.id)
        cur = session.get(User, cur.manager_id) if cur.manager_id else None
    return m.id


def _clean_roles(roles: list[str]) -> list[str]:
    rs = {r.strip().upper() for r in roles}
    if bad := sorted(rs - set(ROLES)):
        raise HTTPException(422, f"Unknown roles {bad}")
    if not rs:
        raise HTTPException(422, "Choose at least one role")
    return sorted(rs, key=ROLES.index)


def _check_department(session: Session, dept: str) -> None:
    allowed = user_departments(session)
    if dept not in allowed:
        raise HTTPException(422, f"Department must be one of: {', '.join(allowed)}")


def _active_admins(session: Session) -> list[User]:
    return [u for u in session.exec(select(User)).all() if u.is_active and Role.ADM in (u.roles or [])]


def _issue_invite(u: User, by: Actor) -> str:
    token = new_token()
    u.invite_token_hash = token_hash(token)
    u.invite_expires_at = utcnow() + timedelta(days=INVITE_DAYS)
    u.invited_by = by.name
    return token


def _get(session: Session, user_id: str) -> User:
    u = session.get(User, user_id)
    if not u:
        raise HTTPException(404, "Person not found")
    return u


@router.get("/people")
def people(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="manage people")
    names = _names(session)
    return {"people": [person_view(u, names) for u in session.exec(select(User).order_by(User.name)).all()],
            "roles": [{"code": r, "label": Role.LABELS[r]} for r in ROLES], "departments": user_departments(session)}


@router.post("/people", status_code=201)
def invite(body: PersonIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Create a membership and a one-time invitation link (valid INVITE_DAYS). Share the link with the
    person yourself; Innovexa does not send email yet. Only the link's hash is stored."""
    require(user, Role.ADM, action="invite people")
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    _check_department(session, body.department)
    roles = _clean_roles(body.roles)
    if session.exec(select(User).where(User.email == email).execution_options(skip_tenant=True)).first():
        raise HTTPException(409, "Someone with this email already has an account")
    uid = f"u-{secrets.token_hex(5)}"
    u = User(id=uid, name=body.name.strip(), email=email, department=body.department, title=body.title.strip(),
             roles=roles, sme_area=body.sme_area if Role.SME in roles else None,
             manager_id=_check_manager(session, uid, body.manager_id))
    token = _issue_invite(u, user)
    session.add(u)
    audit(session, "access", user.name, actor_id=user.id, note=f"Invited {u.name} ({', '.join(roles)})")
    session.commit()
    return {"person": person_view(u, _names(session)), "invite_path": f"/accept?token={token}"}


@router.post("/people/{user_id}/invite")
def reissue_invite(user_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="invite people")
    u = _get(session, user_id)
    if u.password_hash or not u.email:
        raise HTTPException(409, "This person has already accepted or is a demo identity")
    token = _issue_invite(u, user)
    session.add(u)
    audit(session, "access", user.name, actor_id=user.id, note=f"New invitation link for {u.name}")
    session.commit()
    return {"person": person_view(u), "invite_path": f"/accept?token={token}"}


@router.put("/people/{user_id}")
def update_person(user_id: str, body: PersonUpdate, user: Actor = Depends(current_user),
                  session: Session = Depends(get_session)):
    """Change department/roles. Past decisions and review authorship are not rewritten (they store names/ids)."""
    require(user, Role.ADM, action="change roles")
    u = _get(session, user_id)
    _check_department(session, body.department)
    roles = _clean_roles(body.roles)
    if Role.ADM not in roles and Role.ADM in (u.roles or []):
        if u.id == user.id:
            raise HTTPException(409, "You cannot remove your own administrator role")
        if len(_active_admins(session)) <= 1:
            raise HTTPException(409, "The company needs at least one administrator")
    before = f"{u.department}/{','.join(u.roles or [])}"
    u.department, u.title, u.roles = body.department, body.title.strip(), roles
    u.sme_area = body.sme_area if Role.SME in roles else None
    note = f"{u.name}: {before} -> {u.department}/{','.join(roles)}"
    if "manager_id" in body.model_fields_set and body.manager_id != u.manager_id:
        u.manager_id = _check_manager(session, u.id, body.manager_id)
        m = session.get(User, u.manager_id) if u.manager_id else None
        note += f"; reports to {m.name if m else 'nobody'} (applies to ideas submitted from now on)"
    session.add(u)
    audit(session, "access", user.name, actor_id=user.id, note=note)
    session.commit()
    return person_view(u, _names(session))


@router.post("/people/{user_id}/suspend")
def suspend(user_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="suspend people")
    u = _get(session, user_id)
    if u.id == user.id:
        raise HTTPException(409, "You cannot suspend yourself")
    if Role.ADM in (u.roles or []) and len(_active_admins(session)) <= 1:
        raise HTTPException(409, "The company needs at least one administrator")
    u.is_active = False
    session.add(u)
    for a in session.exec(select(AuthSession).where(AuthSession.user_id == u.id,
                                                    AuthSession.revoked_at == None)).all():  # noqa: E711
        a.revoked_at = utcnow()
        session.add(a)
    audit(session, "access", user.name, actor_id=user.id, note=f"Suspended {u.name}; signed out everywhere")
    session.commit()
    return person_view(u)


@router.post("/people/{user_id}/reactivate")
def reactivate(user_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="reactivate people")
    u = _get(session, user_id)
    u.is_active = True
    session.add(u)
    audit(session, "access", user.name, actor_id=user.id, note=f"Reactivated {u.name}")
    session.commit()
    return person_view(u)


def setup_checks(session: Session) -> list[dict]:
    """What must be confirmed before launch. Seeded values are templates, never confirmations."""
    prof = active_profile(session)
    pol = active_policy(session)
    users = [u for u in session.exec(select(User)).all() if u.is_active]
    has_role = lambda *r: [u for u in users if set(r) & set(u.roles or [])]  # noqa: E731
    return [
        {"key": "profile", "label": "Describe your company", "required": True,
         "done": prof.created_by != "system" and prof.industry != "Not set yet" and bool(prof.strategic_priorities),
         "hint": "Industry, products and at least one strategic priority."},
        {"key": "departments", "label": "Add your departments", "required": True,
         "done": bool(stored_departments(session)) or is_demo_tenant(session),
         "hint": "List the departments ideas come from and are routed to."},
        {"key": "policy", "label": "Confirm your approval policy", "required": True,
         "done": pol.created_by != "system",
         "hint": "The starting threshold is only an example. Save your own."},
        {"key": "approvers", "label": "Assign at least one approver", "required": True,
         "done": bool(has_role(Role.DEP, Role.LDR)), "hint": "A Department head or Leadership role."},
        {"key": "reviewers", "label": "Assign at least one reviewer", "required": True,
         "done": bool(has_role(Role.REV)), "hint": "Reviewers pick up ideas from people without a reporting manager."},
        {"key": "managers", "label": "Set reporting managers", "required": False,
         "done": any(u.manager_id for u in users),
         "hint": "Each person's manager reviews and approves their ideas within the budget limit."},
        {"key": "employees", "label": "Invite your people", "required": False,
         "done": len(users) > len(has_role(Role.ADM)), "hint": "Everyone invited can submit ideas."},
    ]


class DepartmentsIn(BaseModel):
    departments: list[str] = Field(max_length=60)


@router.get("/departments")
def departments(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    return {"departments": [d for d in idea_departments(session) if d != "Other"],
            "people_departments": user_departments(session)}


@router.put("/departments")
def set_departments(body: DepartmentsIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """The company's own department list (used for ideas, routing and people). Renaming or removing a
    department never changes existing ideas or people; they keep the name they were saved with."""
    require(user, Role.ADM, action="edit departments")
    clean = save_departments(session, body.departments)
    if not clean:
        raise HTTPException(422, "Add at least one department")
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"Departments: {', '.join(clean)}")
    session.commit()
    return departments(user, session)


@router.get("/setup")
def setup(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="view the setup checklist")
    t = session.get(Tenant, user.tenant_id)
    checks = setup_checks(session)
    return {"tenant": {"id": t.id, "name": t.name, "status": t.status, "is_demo": t.is_demo,
                       "activated_at": t.activated_at, "activated_by": t.activated_by},
            "checks": checks, "ready": all(c["done"] for c in checks if c["required"])}


@router.post("/launch")
def launch(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Explicit activation by a Company Admin once every required check passes (spec section 4, step 8)."""
    require(user, Role.ADM, action="launch the workspace")
    t = session.get(Tenant, user.tenant_id)
    if t.status == "active":
        raise HTTPException(409, "The workspace is already live")
    if t.status != "pending_setup":
        raise HTTPException(409, f"The workspace is {t.status}")
    missing = [c["label"] for c in setup_checks(session) if c["required"] and not c["done"]]
    if missing:
        raise HTTPException(409, "Not ready to launch: " + "; ".join(missing))
    t.status, t.activated_at, t.activated_by = "active", utcnow(), user.name
    session.add(t)
    audit(session, "settings_changed", user.name, actor_id=user.id,
          note=f"Workspace launched (profile v{active_profile(session).version}, policy v{active_policy(session).version})")
    session.commit()
    return {"status": t.status}
