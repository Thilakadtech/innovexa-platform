"""Integration with the core idea lifecycle and permissions.

Delivery moves ideas through Approved -> In Implementation -> Implemented -> Impact Verified,
always with an audit event, and checks who may assign owners and verify actuals.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session, select

from app.audit import audit
from app.auth import Actor, can_view, is_line_manager, is_submitter
from app.models import Decision, Idea, Role, Status, User, utcnow


def load(session: Session, idea_id: str, actor: Optional[Actor] = None) -> Idea:
    idea = session.get(Idea, idea_id)
    if not idea or (actor and not can_view(session, actor, idea)):
        raise HTTPException(404, f"{idea_id} not found")
    return idea


def idea_status(session: Session, idea_id: str) -> Optional[str]:
    idea = session.get(Idea, idea_id)
    return idea.status if idea else None


def approval(session: Session, idea_id: str) -> Optional[Decision]:
    return session.exec(select(Decision).where(Decision.idea_id == idea_id, Decision.outcome == Status.APPROVED)
                        .order_by(Decision.id.desc())).first()


def can_assign_owner(session: Session, actor: Actor, idea: Idea) -> tuple[bool, str]:
    """Only an authorised approver for this idea assigns the lead owner (PRD FR-15)."""
    if is_submitter(actor, idea):
        return False, "The contributor cannot assign their own idea's owner."
    if actor.has(Role.LDR) or is_line_manager(actor, idea):
        return True, ""
    d = approval(session, idea.id)
    dept = (d.route_detail or {}).get("approver_department") if d else None
    if d and d.route == "department_head" and actor.has(Role.DEP) and actor.department == dept:
        return True, ""
    return False, "Only the reporting manager, the approving department head or leadership can assign an owner."


def can_verify(actor: Actor, owner_id: Optional[str], reporter_id: Optional[str]) -> tuple[bool, str]:
    """Independent verification (PRD FR-18): never the reporting owner or the reporter."""
    if actor.id in {owner_id, reporter_id}:
        return False, "Self-verification is blocked: an independent reviewer or finance representative must verify."
    if actor.has(Role.REV, Role.DEP, Role.LDR) or (actor.has(Role.SME) and actor.sme_area == "financial"):
        return True, ""
    return False, "Only an authorised reviewer, department head, leadership or finance specialist can verify."


def user(session: Session, user_id: str) -> User:
    u = session.get(User, user_id)
    if not u:
        raise HTTPException(422, f"Unknown user {user_id}")
    return u


def move(session: Session, idea_ids: list[str], frm: set[str], to: str, actor: Actor, note: str) -> None:
    for iid in idea_ids:
        idea = session.get(Idea, iid)
        if idea and idea.status in frm:
            old, idea.status, idea.updated_at = idea.status, to, utcnow()
            session.add(idea)
            audit(session, "status_changed", actor.name, actor_id=actor.id, idea_id=iid, revision=idea.revision,
                  from_status=old, to_status=to, note=note)


def log(session: Session, idea_ids: list[str], kind: str, actor: Actor, note: str) -> None:
    for iid in idea_ids:
        idea = session.get(Idea, iid)
        audit(session, kind, actor.name, actor_id=actor.id, idea_id=iid, revision=idea.revision if idea else 0, note=note)
