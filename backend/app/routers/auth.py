"""Pilot sign-in (decision D-02): email + password, server-side session in an HttpOnly cookie.

- Passwords are scrypt-hashed (app/security.py); only a hash of the session token is stored.
- Failed sign-ins are limited per email+IP; the error never says whether the email exists.
- Cookie: HttpOnly, SameSite=Lax, Secure when COOKIE_SECURE=true (use behind HTTPS).
- State-changing requests carrying the cookie must also send X-Requested-With (CSRF guard in main.py).
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..audit import audit
from ..auth import Actor, current_user
from ..config import (COOKIE_SECURE, DEMO_MODE, LOGIN_LOCK_MINUTES, LOGIN_MAX_FAILURES, PASSWORD_MIN_LENGTH,
                      SESSION_COOKIE, SESSION_HOURS)
from ..db import get_session
from ..models import AuthSession, Tenant, User, utcnow
from ..security import hash_password, new_token, password_problem, token_hash, verify_password
from ..tenancy import bind_tenant

router = APIRouter(prefix="/api/auth")

_failures: dict[str, deque] = defaultdict(deque)  # in-process limiter (one backend process in the pilot)


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


def _key(request: Request, email: str) -> str:
    return f"{email}|{request.client.host if request.client else '-'}"


def _locked(key: str) -> bool:
    q, cutoff = _failures[key], time.monotonic() - LOGIN_LOCK_MINUTES * 60
    while q and q[0] < cutoff:
        q.popleft()
    return len(q) >= LOGIN_MAX_FAILURES


@router.get("/config")
def auth_config():
    """What the sign-in screen should offer."""
    return {"demo_mode": DEMO_MODE, "password_login": True, "password_min_length": PASSWORD_MIN_LENGTH}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, session: Session = Depends(get_session)):
    email = body.email.strip().lower()
    key = _key(request, email)
    if _locked(key):
        raise HTTPException(429, f"Too many failed attempts. Try again in {LOGIN_LOCK_MINUTES} minutes.")
    u = session.exec(select(User).where(User.email == email).execution_options(skip_tenant=True)).first()
    ok = verify_password(body.password, u.password_hash if u else None)
    t = session.get(Tenant, u.tenant_id) if u else None
    if not ok or not u.is_active or not t or t.status not in ("active", "pending_setup"):
        _failures[key].append(time.monotonic())
        raise HTTPException(401, "Email or password is incorrect")
    _failures.pop(key, None)
    return _start_session(u, t, request, response, session, "Password sign-in")


def _start_session(u: User, t: Tenant, request: Request, response: Response, session: Session, note: str) -> dict:
    token = new_token()
    session.add(AuthSession(token_hash=token_hash(token), user_id=u.id,
                            expires_at=utcnow() + timedelta(hours=SESSION_HOURS),
                            ip=request.client.host if request.client else None,
                            user_agent=(request.headers.get("user-agent") or "")[:300]))
    bind_tenant(session, u.tenant_id)
    audit(session, "signed_in", u.name, actor_id=u.id, note=note)
    session.commit()
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", secure=COOKIE_SECURE,
                        max_age=int(SESSION_HOURS * 3600), path="/")
    return {"id": u.id, "name": u.name, "department": u.department, "title": u.title, "roles": u.roles,
            "tenant_id": u.tenant_id, "tenant_name": t.name, "tenant_status": t.status}


class AcceptIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=1024)


def _invited(session: Session, token: str) -> tuple[User, Tenant]:
    u = session.exec(select(User).where(User.invite_token_hash == token_hash(token))
                     .execution_options(skip_tenant=True)).first()
    t = session.get(Tenant, u.tenant_id) if u else None
    exp = u.invite_expires_at.replace(tzinfo=None) if u and u.invite_expires_at else None
    if not u or not t or not u.is_active or u.password_hash or not exp or exp <= utcnow().replace(tzinfo=None) \
            or t.status not in ("active", "pending_setup"):
        raise HTTPException(404, "This invitation link is not valid or has expired. Ask your administrator for a new one.")
    return u, t


@router.get("/invite")
def invite_info(token: str, session: Session = Depends(get_session)):
    u, t = _invited(session, token)
    return {"name": u.name, "email": u.email, "tenant_name": t.name, "password_min_length": PASSWORD_MIN_LENGTH}


@router.post("/accept")
def accept_invite(body: AcceptIn, request: Request, response: Response, session: Session = Depends(get_session)):
    """The invited person chooses a password; the one-time link stops working and they are signed in."""
    u, t = _invited(session, body.token)
    if problem := password_problem(body.password, PASSWORD_MIN_LENGTH):
        raise HTTPException(422, problem)
    u.password_hash = hash_password(body.password)
    u.invite_token_hash, u.invite_expires_at = None, None
    session.add(u)
    return _start_session(u, t, request, response, session, "Accepted invitation")


@router.post("/logout")
def logout(request: Request, response: Response, session: Session = Depends(get_session)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        a = session.get(AuthSession, token_hash(token))
        if a and not a.revoked_at:
            a.revoked_at = utcnow()
            session.add(a)
            session.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.post("/password")
def change_password(body: PasswordChangeIn, request: Request, user: Actor = Depends(current_user),
                    session: Session = Depends(get_session)):
    u = session.get(User, user.id)
    if not u.password_hash or not verify_password(body.current_password, u.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if problem := password_problem(body.new_password, PASSWORD_MIN_LENGTH):
        raise HTTPException(422, problem)
    u.password_hash = hash_password(body.new_password)
    session.add(u)
    # Sign out every other session of this user.
    current = token_hash(request.cookies.get(SESSION_COOKIE, ""))
    for a in session.exec(select(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at == None)).all():  # noqa: E711
        if a.token_hash != current:
            a.revoked_at = utcnow()
            session.add(a)
    audit(session, "password_changed", u.name, actor_id=u.id)
    session.commit()
    return {"ok": True}
