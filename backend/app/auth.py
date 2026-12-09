"""Identity and access (PRD FR-01).

The browser only says WHICH seeded user it is (X-User-Id header after the demo
user picker). Roles and department are always resolved here, server-side, from the
`user` table; a client cannot grant itself a role. Swapping in real SSO later only
changes `current_user`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from fastapi import Depends, Header, HTTPException
from sqlmodel import Session, select

from .config import TRIAGE_USER_IDS
from .db import get_session
from .models import Idea, IdeaAccess, ReviewAssignment, Role, Tenant, User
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


def current_user(x_user_id: Optional[str] = Header(default=None),
                 session: Session = Depends(get_session)) -> Actor:
    if not x_user_id:
        raise HTTPException(401, "Sign in: pick a demo user (X-User-Id header missing)")
    # Sign-in lookup happens before any tenant is known, so it is the one query allowed to skip the filter.
    u = session.get(User, x_user_id.strip(), execution_options={"skip_tenant": True})
    if not u:
        raise HTTPException(401, f"Unknown user {x_user_id}")
    t = session.get(Tenant, u.tenant_id)
    if not t or t.status != "active":
        raise HTTPException(403, "Your organisation's workspace is not active")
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


def granted_ids(session: Session, actor: Actor) -> set[str]:
    ids = set(session.exec(select(IdeaAccess.idea_id).where(IdeaAccess.user_id == actor.id)).all())
    ids |= set(session.exec(select(ReviewAssignment.idea_id).where(ReviewAssignment.reviewer_id == actor.id)).all())
    return ids


def can_view(session: Session, actor: Actor, idea: Idea, _granted: Optional[set] = None) -> bool:
    """Normal ideas are company-discoverable. Sensitive ideas: contributor plus explicitly
    authorised reviewers, approvers and owners. Admin and leadership get no implicit access."""
    if (idea.visibility or "normal") != "sensitive":
        return True
    if is_submitter(actor, idea) or actor.id in TRIAGE_USER_IDS:
        return True
    granted = _granted if _granted is not None else granted_ids(session, actor)
    return idea.id in granted


def hidden_idea_ids(session: Session, actor: Actor) -> set[str]:
    """Sensitive ideas this user may not see (excluded from lists, search, similarity, dashboards)."""
    granted = granted_ids(session, actor)
    sens = session.exec(select(Idea).where(Idea.visibility == "sensitive")).all()
    return {i.id for i in sens if not can_view(session, actor, i, granted)}


def grant(session: Session, idea_id: str, user_id: str, reason: str) -> None:
    exists = session.exec(select(IdeaAccess).where(IdeaAccess.idea_id == idea_id,
                                                   IdeaAccess.user_id == user_id)).first()
    if not exists:
        session.add(IdeaAccess(idea_id=idea_id, user_id=user_id, reason=reason))
