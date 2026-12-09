"""Innovexa platform console (onboarding spec sections 3, 4, 10, 11): sales-assisted tenant creation.

A Platform Admin (role PLT, in the platform workspace) can create a customer tenant together with its
first Company Admin (a one-time invitation link), see operational metadata (status, people counts,
dates) and suspend or restore a tenant. A Platform Admin never sees tenant content: no ideas,
profiles, comments or evaluations are returned here, and their own session stays bound to the
platform workspace, which holds no customer records.
"""
from __future__ import annotations

import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..audit import audit
from ..auth import Actor, current_user, require
from ..config import INVITE_DAYS, PLATFORM_TENANT_ID
from ..departments import ADMIN_DEPARTMENT
from ..db import engine, get_session
from ..models import AuthSession, Role, Tenant, User, utcnow
from ..security import new_token, token_hash
from ..tenancy import bind_tenant

router = APIRouter(prefix="/api/platform")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class TenantIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    admin_name: str = Field(min_length=2, max_length=120)
    admin_email: str = Field(max_length=320)


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _slug(name: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", name.lower())).strip("-")[:24] or "company"


def _tenant_row(t: Tenant, users: list[User]) -> dict:
    mine = [u for u in users if u.tenant_id == t.id]
    admins = [u for u in mine if Role.ADM in (u.roles or [])]
    return {
        "id": t.id, "name": t.name, "status": t.status, "is_demo": t.is_demo, "created_at": t.created_at,
        "activated_at": t.activated_at, "people": len(mine), "active_people": sum(1 for u in mine if u.password_hash),
        "admins": [{"id": a.id, "name": a.name, "email": a.email,
                    "status": "active" if a.password_hash else ("invited" if a.invite_token_hash else "demo")}
                   for a in admins],
    }


def _all(session: Session):
    tenants = [t for t in session.exec(select(Tenant).order_by(Tenant.created_at)).all() if t.id != PLATFORM_TENANT_ID]
    users = session.exec(select(User).execution_options(skip_tenant=True)).all()
    return tenants, users


@router.get("/tenants")
def tenants(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.PLT, action="manage tenants")
    ts, users = _all(session)
    return {"tenants": [_tenant_row(t, users) for t in ts]}


@router.post("/tenants", status_code=201)
def create_tenant(body: TenantIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Create a tenant in Pending Setup with its first Company Admin. The tenant id is generated here and
    never taken from the browser. Possible duplicates are refused, not merged (spec section 4, step 4)."""
    require(user, Role.PLT, action="create tenants")
    email = body.admin_email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid admin email address")
    ts, users = _all(session)
    if any(_norm(t.name) == _norm(body.name) for t in ts):
        raise HTTPException(409, "A company with this name already exists. Check it is not a duplicate.")
    if any((u.email or "") == email for u in users):
        raise HTTPException(409, "Someone with this email already has an account")
    tid = f"t-{_slug(body.name)}-{secrets.token_hex(2)}"
    token = new_token()
    with Session(engine) as s:  # a system session bound to the NEW tenant: the only place it is written
        s.add(Tenant(id=tid, name=body.name.strip(), status="pending_setup"))
        s.commit()
        bind_tenant(s, tid)
        s.add(User(id=f"u-{secrets.token_hex(5)}", name=body.admin_name.strip(), email=email,
                   department=ADMIN_DEPARTMENT, title="Company admin", roles=[Role.EMP, Role.ADM],
                   invite_token_hash=token_hash(token), invite_expires_at=utcnow() + timedelta(days=INVITE_DAYS),
                   invited_by=f"{user.name} (Innovexa)"))
        audit(s, "settings_changed", f"{user.name} (Innovexa)", note=f"Tenant created; first admin {body.admin_name} invited")
        s.commit()
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"Created tenant {body.name} ({tid})")
    session.commit()
    ts, users = _all(session)
    return {"tenant": _tenant_row(next(t for t in ts if t.id == tid), users), "invite_path": f"/accept?token={token}"}


def _tenant(session: Session, tenant_id: str) -> Tenant:
    t = session.get(Tenant, tenant_id)
    if not t or t.id == PLATFORM_TENANT_ID:
        raise HTTPException(404, "Tenant not found")
    return t


@router.post("/tenants/{tenant_id}/admin-invite")
def reissue_admin_invite(tenant_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """New one-time link for a tenant admin who has not accepted yet (support action, audited)."""
    require(user, Role.PLT, action="manage tenants")
    t = _tenant(session, tenant_id)
    with Session(engine) as s:
        bind_tenant(s, t.id)
        pending = [u for u in s.exec(select(User)).all()
                   if Role.ADM in (u.roles or []) and not u.password_hash and u.email and u.is_active]
        if not pending:
            raise HTTPException(409, "No admin is waiting to accept an invitation")
        a = pending[0]
        token = new_token()
        a.invite_token_hash, a.invite_expires_at = token_hash(token), utcnow() + timedelta(days=INVITE_DAYS)
        s.add(a)
        audit(s, "access", f"{user.name} (Innovexa)", note=f"New admin invitation link for {a.name}")
        s.commit()
    return {"invite_path": f"/accept?token={token}"}


@router.post("/tenants/{tenant_id}/admins/{admin_id}/reset-password")
def reset_admin_password(tenant_id: str, admin_id: str, user: Actor = Depends(current_user),
                         session: Session = Depends(get_session)):
    """Support action for a company admin who is locked out: their password is cleared, every session they
    have is signed out, and a new one-time link lets them choose a new password. The platform admin never
    sees or sets the password. Audited in both the platform and the tenant workspace."""
    require(user, Role.PLT, action="manage tenants")
    t = _tenant(session, tenant_id)
    with Session(engine) as s:
        bind_tenant(s, t.id)
        a = s.get(User, admin_id)
        if not a or a.tenant_id != t.id or Role.ADM not in (a.roles or []):
            raise HTTPException(404, "Admin not found in this company")
        if not a.email:
            raise HTTPException(409, "Demo identities have no password to reset")
        if not a.is_active:
            raise HTTPException(409, "This admin is suspended in their company")
        token = new_token()
        a.password_hash = None
        a.invite_token_hash, a.invite_expires_at = token_hash(token), utcnow() + timedelta(days=INVITE_DAYS)
        s.add(a)
        for sess in s.exec(select(AuthSession).where(AuthSession.user_id == a.id, AuthSession.revoked_at == None)).all():  # noqa: E711
            sess.revoked_at = utcnow()
            s.add(sess)
        audit(s, "access", f"{user.name} (Innovexa)", note=f"Password reset for admin {a.name}; new set-password link issued")
        s.commit()
        name = a.name
    audit(session, "access", user.name, actor_id=user.id, note=f"Reset password for {name} (admin of {t.name})")
    session.commit()
    ts, users = _all(session)
    return {"invite_path": f"/accept?token={token}", "tenant": _tenant_row(t, users)}


@router.post("/tenants/{tenant_id}/{action}")
def set_status(tenant_id: str, action: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Suspend blocks sign-in for everyone in the tenant; restore returns it to its previous state.
    Records and configuration are kept (spec section 11)."""
    require(user, Role.PLT, action="manage tenants")
    t = _tenant(session, tenant_id)
    if action == "suspend":
        if t.status == "suspended":
            raise HTTPException(409, "Already suspended")
        t.status = "suspended"
    elif action == "restore":
        if t.status != "suspended":
            raise HTTPException(409, "Not suspended")
        t.status = "active" if t.activated_at or t.is_demo else "pending_setup"
    else:
        raise HTTPException(404, "Unknown action")
    session.add(t)
    audit(session, "settings_changed", user.name, actor_id=user.id, note=f"Tenant {t.name}: {action}")
    session.commit()
    ts, users = _all(session)
    return _tenant_row(t, users)
