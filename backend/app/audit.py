"""Audit helper: every state-changing action writes one HistoryEvent (PRD FR-20)."""
from typing import Optional

from sqlmodel import Session

from .models import HistoryEvent


def audit(session: Session, kind: str, actor_name: str, *, idea_id: Optional[str] = None, revision: int = 0,
          actor_id: Optional[str] = None, note: Optional[str] = None,
          from_status: Optional[str] = None, to_status: Optional[str] = None) -> HistoryEvent:
    ev = HistoryEvent(idea_id=idea_id, revision=revision, kind=kind, actor=actor_name, actor_id=actor_id,
                      note=note, from_status=from_status, to_status=to_status)
    session.add(ev)
    return ev
