"""Assessment engine v2 endpoints: problem validation records, company evidence classification and
"why do these two assessments differ". The AI never calls these; only people do."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..audit import audit
from ..auth import Actor, current_user, is_submitter, require
from ..db import get_session
from ..evaluation.service import explain_difference
from ..models import Attachment, Evaluation, ProblemValidation, Role, utcnow
from .ideas import detail, get_idea, schedule_evaluation

router = APIRouter(prefix="/api")
VALIDATOR_ROLES = (Role.REV, Role.SME, Role.DEP, Role.LDR)


class ValidationIn(BaseModel):
    status: Literal["not_validated", "partially_validated", "validated", "disputed", "not_required"]
    source: Literal["hr", "department_head", "finance", "security", "engineering", "customer", "process_owner",
                    "pilot", "measurement", "other"] = "other"
    note: str = Field(min_length=10, max_length=4000, description="What was checked and what was found")


def can_validate(user: Actor, idea) -> bool:
    if is_submitter(user, idea):
        return False  # the contributor cannot validate their own problem statement
    return user.has(*VALIDATOR_ROLES) or (getattr(idea, "manager_id", None) == user.id)


@router.post("/ideas/{idea_id}/validation", status_code=201)
def record_validation(idea_id: str, body: ValidationIn, bg: BackgroundTasks, user: Actor = Depends(current_user),
                      session: Session = Depends(get_session)):
    """An authorised person records validation evidence about the idea's problem. This sets the problem-validation
    status shown on the idea and is used as validation evidence. It is not an approval. Recording it automatically
    starts a new assessment (default provider) so the shown result always reflects the latest validation evidence."""
    idea = get_idea(session, idea_id, user)
    if not can_validate(user, idea):
        raise HTTPException(403, "Only a reviewer, specialist, department head, leadership or the reporting manager "
                                 "(not the contributor) can record problem validation")
    session.add(ProblemValidation(idea_id=idea_id, revision=idea.revision, status=body.status, source=body.source,
                                  note=body.note.strip(), actor_id=user.id, actor_name=user.name,
                                  actor_role=user.role_label))
    audit(session, "validation", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"Problem validation: {body.status.replace('_', ' ')} ({body.source.replace('_', ' ')}). {body.note.strip()[:300]} A new assessment runs automatically.")
    session.commit()  # committed first so the new run's frozen context includes this record
    schedule_evaluation(session, bg, idea)  # the run logs its own "evaluated" event when it finishes
    return detail(idea_id, user, session)


@router.get("/ideas/{idea_id}/evaluations/compare")
def compare(idea_id: str, a: int, b: int, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Plain-language reasons why two assessment runs of this idea differ."""
    get_idea(session, idea_id, user)
    ea, eb = session.get(Evaluation, a), session.get(Evaluation, b)
    if not ea or not eb or ea.idea_id != idea_id or eb.idea_id != idea_id:
        raise HTTPException(404, "Assessment run not found for this idea")
    return {"a": a, "b": b, "reasons": explain_difference(ea, eb),
            "scores": {a: ea.weighted_score, b: eb.weighted_score}}


class EvidenceIn(BaseModel):
    evidence_kind: Literal["context", "evidence"]
    validation_status: Optional[Literal["unverified", "verified", "disputed"]] = None


@router.patch("/files/{att_id}/evidence")
def classify_company_document(att_id: str, body: EvidenceIn, user: Actor = Depends(current_user),
                              session: Session = Depends(get_session)):
    """Company documents are "context" by default. An administrator can classify one as company evidence
    (surveys, KPIs, incident trends...) and mark it verified. Only evidence documents enter assessments."""
    require(user, Role.ADM, action="classify company documents")
    a = session.get(Attachment, att_id)
    if not a or a.purpose != "company":
        raise HTTPException(404, "Company document not found")
    a.evidence_kind = body.evidence_kind
    status = body.validation_status or (a.validation_status if body.evidence_kind == "evidence" else None) or \
        ("unverified" if body.evidence_kind == "evidence" else None)
    if status != a.validation_status:
        a.validation_status = status
        a.verified_by, a.verified_at = (user.name, utcnow()) if status == "verified" else (None, None)
    session.add(a)
    audit(session, "settings_changed", user.name, actor_id=user.id,
          note=f"Company document {a.filename}: {body.evidence_kind}" + (f", {status}" if status else ""))
    session.commit()
    return {"id": a.id, "evidence_kind": a.evidence_kind, "validation_status": a.validation_status,
            "verified_by": a.verified_by, "verified_at": a.verified_at}


@router.get("/company-evidence")
def list_company_evidence(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="see company documents")
    rows = session.exec(select(Attachment).where(Attachment.purpose == "company").order_by(Attachment.created_at)).all()
    return [{"id": a.id, "filename": a.filename, "evidence_kind": a.evidence_kind or "context",
             "validation_status": a.validation_status, "verified_by": a.verified_by, "verified_at": a.verified_at,
             "text_chars": a.text_chars} for a in rows]
