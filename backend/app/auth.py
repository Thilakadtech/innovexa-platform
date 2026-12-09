"""Identity and access (PRD FR-01).

The browser only says WHICH seeded user it is (X-User-Id header after the demo
user picker). Roles and department are always resolved here, server-side, from the
`user` table; a client cannot grant itself a role. Swapping in real SSO later only
changes `current_user`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from fastapi import Depends, HTTPException, Request
from sqlmodel import Session, select

from .config import DEMO_MODE, PLATFORM_TENANT_ID, SESSION_COOKIE, TRIAGE_USER_IDS
from .db import get_session
from .models import AuthSession, Idea, IdeaAccess, ReviewAssignment, Role, Tenant, User, utcnow
from .security import token_hash
from .tenancy import bind_tenant


@dataclass
class Actor:
    id: str
    name: str
    department: str
    roles: set = field(default_factory=set)
    sme_area: Optional[str] = None
    tenant_id: Optional[str] = None

    def has(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))

    @property
    def role_label(self) -> str:
        order = [Role.LDR, Role.DEP, Role.REV, Role.SME, Role.OWN, Role.ADM, Role.EMP]
        top = next((r for r in order if r in self.roles), Role.EMP)
        return Role.LABELS[top]

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "department": self.department,
                "roles": sorted(self.roles), "sme_area": self.sme_area, "tenant_id": self.tenant_id}


def actor_from(u: User) -> Actor:
    return Actor(id=u.id, name=u.name, department=u.department, roles=set(u.roles or []), sme_area=u.sme_area,
                 tenant_id=u.tenant_id)


def _resolve_session_user(request: Request, session: Session) -> Optional[User]:
    """User of a valid sign-in cookie, or None."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    a = session.get(AuthSession, token_hash(token))
    if not a or a.revoked_at or _naive(a.expires_at) <= _naive(utcnow()):
        return None
    return session.get(User, a.user_id, execution_options={"skip_tenant": True})


def _naive(d):
    return d.replace(tzinfo=None) if d and d.tzinfo else d


def current_user(request: Request, session: Session = Depends(get_session)) -> Actor:
    """Who is calling. A sign-in cookie always wins. The X-User-Id header (demo identity picker)
    is accepted only in DEMO_MODE, only for demo identities without a password, in a demo tenant.
    The user lookups run before any tenant is known, so they are the only queries that skip the filter."""
    u = _resolve_session_user(request, session)
    if u is None:
        x_user_id = (request.headers.get("x-user-id") or "").strip()
        if not x_user_id:
            raise HTTPException(401, "Please sign in")
        if not DEMO_MODE:
            raise HTTPException(401, "Please sign in (demo identities are switched off)")
        u = session.get(User, x_user_id, execution_options={"skip_tenant": True})
        if not u:
            raise HTTPException(401, f"Unknown user {x_user_id}")
        if u.password_hash:
            raise HTTPException(401, "This account signs in with a password")
    if not u.is_active:
        raise HTTPException(401, "This account is disabled")
    t = session.get(Tenant, u.tenant_id)
    if not t or t.status not in ("active", "pending_setup"):
        raise HTTPException(403, "Your organisation's workspace is not active")
    if t.status == "pending_setup" and Role.ADM not in (u.roles or []):
        # An unfinished workspace is open to its administrators only (onboarding spec section 4, step 7).
        raise HTTPException(403, "Your organisation's workspace is still being set up")
    if not request.cookies.get(SESSION_COOKIE) and not t.is_demo and not (
            DEMO_MODE and t.id == PLATFORM_TENANT_ID and not u.password_hash):
        raise HTTPException(401, "Please sign in")
    bind_tenant(session, u.tenant_id)
    return actor_from(u)


def require(actor: Actor, *roles: str, action: str = "do this") -> None:
    if not actor.has(*roles):
        names = " or ".join(Role.LABELS[r] for r in roles)
        raise HTTPException(403, f"Only {names} can {action}")


# ---------------------------------------------------------------- record-level access

def is_submitter(actor: Actor, idea: Idea) -> bool:
    if idea.submitter_id:
        return idea.submitter_id == actor.id
    return bool(idea.submitter) and actor.name in idea.submitter  # merged ideas list several names


def is_line_manager(actor: Actor, idea: Idea) -> bool:
    """The submitter's reporting manager, captured when the idea was submitted. They triage, review and
    approve it (acting as department head); leadership only joins when the budget is above the limit."""
    return bool(idea.manager_id) and idea.manager_id == actor.id and not is_submitter(actor, idea)


def granted_ids(session: Session, actor: Actor) -> set[str]:
    ids = set(session.exec(select(IdeaAccess.idea_id).where(IdeaAccess.user_id == actor.id)).all())
    ids |= set(session.exec(select(ReviewAssignment.idea_id).where(ReviewAssignment.reviewer_id == actor.id)).all())
    return ids


IDEA_ROLES = (Role.EMP, Role.REV, Role.SME, Role.DEP, Role.LDR, Role.OWN)


def works_with_ideas(actor: Actor) -> bool:
    """Administrator-only (and platform) accounts manage the workspace but never see ideas."""
    return actor.has(*IDEA_ROLES)


def can_view(session: Session, actor: Actor, idea: Idea, _granted: Optional[set] = None) -> bool:
    """Normal ideas are company-discoverable to anyone with an idea role. Sensitive ideas: contributor
    plus explicitly authorised reviewers, approvers and owners. Admin and leadership get no implicit
    access, and an administrator-only account sees no ideas at all."""
    if not works_with_ideas(actor):
        return False
    if (idea.visibility or "normal") != "sensitive":
        return True
    if is_submitter(actor, idea) or is_line_manager(actor, idea) or actor.id in TRIAGE_USER_IDS:
        return True
    granted = _granted if _granted is not None else granted_ids(session, actor)
    return idea.id in granted


def hidden_idea_ids(session: Session, actor: Actor) -> set[str]:
    """Sensitive ideas this user may not see (excluded from lists, search, similarity, dashboards)."""
    if not works_with_ideas(actor):
        return set(session.exec(select(Idea.id)).all())
    granted = granted_ids(session, actor)
    sens = session.exec(select(Idea).where(Idea.visibility == "sensitive")).all()
    return {i.id for i in sens if not can_view(session, actor, i, granted)}


def grant(session: Session, idea_id: str, user_id: str, reason: str) -> None:
    exists = session.exec(select(IdeaAccess).where(IdeaAccess.idea_id == idea_id,
                                                   IdeaAccess.user_id == user_id)).first()
    if not exists:
        session.add(IdeaAccess(idea_id=idea_id, user_id=user_id, reason=reason))
