"""Problem Statements: file a problem with evidence, support it, validate it, link ideas to it."""
from __future__ import annotations

from typing import List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import problems as P
from ..audit import audit
from ..auth import Actor, can_view, current_user, is_line_manager, is_submitter, require, works_with_ideas
from ..config import problem_first_required
from ..db import engine, get_session
from ..departments import idea_departments
from ..files import attachment_public as file_public
from ..models import HistoryEvent, Idea, ProblemStatement, ProblemValidation, Role, Status, utcnow
from ..schemas import IdeaIn
from .assessment import ValidationIn

router = APIRouter(prefix="/api")
FILER_ROLES = (Role.EMP, Role.REV, Role.SME, Role.DEP, Role.LDR, Role.OWN)


class ProblemIn(BaseModel):
    title: str = Field(min_length=5, max_length=150)
    department: Optional[str] = Field(default=None, max_length=60)
    statement: str = Field(min_length=20, max_length=5000, description="What hurts, in plain words")
    affected: str = Field(default="", max_length=2000, description="Who is affected")
    frequency: str = Field(default="", max_length=300, description="How often it happens")
    impact: str = Field(default="", max_length=3000, description="What it costs today")
    evidence: str = Field(min_length=20, max_length=5000,
                          description="Evidence that the problem is real: what you saw, data, tickets, complaints")
    attachment_ids: List[str] = Field(default_factory=list, max_length=10)
    # Optional: the filer's own idea for this problem, submitted in the same filing and linked to it.
    idea: Optional[IdeaIn] = None


class LinkIn(BaseModel):
    problem_ids: List[str] = Field(min_length=1, max_length=10)


class SettingsIn(BaseModel):
    visibility: Literal["company", "department"]


def get_problem(session: Session, user: Actor, problem_id: str) -> ProblemStatement:
    p = session.get(ProblemStatement, problem_id)
    if not p or not P.can_view_problem(session, user, p):
        raise HTTPException(404, f"{problem_id} not found")  # a hidden problem answers like a missing one
    return p


def reassess_linked(session: Session, bg: BackgroundTasks, problem_id: str) -> list[str]:
    """Ideas still before a decision are re-assessed so their score reflects the problem's latest evidence."""
    from .ideas import schedule_evaluation
    out = []
    for iid in P.linked_idea_ids(session, problem_id):
        idea = session.get(Idea, iid)
        if idea and idea.status in Status.PRE_APPROVAL:
            schedule_evaluation(session, bg, idea)
            out.append(iid)
    return out


@router.get("/problems/settings")
def problem_settings(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    return {"visibility": P.visibility_mode(session), "problem_first": problem_first_required()}


@router.put("/problems/settings")
def save_problem_settings(body: SettingsIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    require(user, Role.ADM, action="change who sees problem statements")
    P.set_visibility_mode(session, body.visibility)
    audit(session, "settings_changed", user.name, actor_id=user.id,
          note=f"Problem statements are now visible to {'the whole company' if body.visibility == 'company' else 'each department'}")
    session.commit()
    return {"visibility": body.visibility, "problem_first": problem_first_required()}


@router.get("/problems")
def list_problems(q: Optional[str] = None, mine: bool = False, user: Actor = Depends(current_user),
                  session: Session = Depends(get_session)):
    mode = P.visibility_mode(session)
    rows = session.exec(select(ProblemStatement).order_by(ProblemStatement.created_at.desc())).all()
    out = []
    needle = (q or "").strip().lower()
    for p in rows:
        if not P.can_view_problem(session, user, p, mode):
            continue
        if mine and p.submitter_id != user.id:
            continue
        if needle and needle not in f"{p.id} {p.title} {p.statement} {p.department}".lower():
            continue
        out.append(P.problem_summary(session, p, user))
    return {"problems": out, "visibility": mode, "problem_first": problem_first_required()}


@router.post("/problems", status_code=201)
def file_problem(body: ProblemIn, bg: BackgroundTasks, user: Actor = Depends(current_user),
                 session: Session = Depends(get_session)):
    require(user, *FILER_ROLES, action="file problem statements")
    if body.idea is not None:
        require(user, Role.EMP, action="submit ideas")
    allowed = idea_departments(session)
    dept = (body.department or "").strip() or (user.department if user.department in allowed else "Other")
    if dept not in allowed:
        raise HTTPException(422, f"Unknown department {dept}")
    p = ProblemStatement(id=P.next_problem_id(session), title=body.title.strip(), department=dept,
                         statement=body.statement.strip(), affected=body.affected.strip(),
                         frequency=body.frequency.strip(), impact=body.impact.strip(), evidence=body.evidence.strip(),
                         submitter=user.name, submitter_id=user.id)
    session.add(p)
    if body.attachment_ids:
        from .files import link_to_problem
        link_to_problem(session, user, p.id, body.attachment_ids)
    session.flush()
    P.check_now_offline(session, p)  # an instant first check; a live model (if connected) refines it in the background
    audit(session, "problem_filed", user.name, actor_id=user.id, idea_id=p.id,
          note=f"Problem statement filed for {dept} with evidence"
               + (f" and {len(body.attachment_ids)} file(s)" if body.attachment_ids else "") + ".")
    session.commit()
    bg.add_task(P.run_problem_check, engine, user.tenant_id, p.id)
    out = problem_detail(p.id, user, session)
    if body.idea is not None:
        from .ideas import submit_idea
        idea_body = body.idea.model_copy(update={"problem_ids": [p.id]})
        out["created_idea"] = submit_idea(idea_body, bg, user, session)["idea"].id
        out = {**problem_detail(p.id, user, session), "created_idea": out["created_idea"]}
    return out


@router.get("/problems/{problem_id}")
def problem_detail(problem_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    p = get_problem(session, user, problem_id)
    ideas, hidden = [], 0
    from .ideas import latest_eval
    for iid in P.linked_idea_ids(session, p.id):
        idea = session.get(Idea, iid)
        if not idea:
            continue
        if not can_view(session, user, idea):
            hidden += 1
            continue
        ev = latest_eval(session, iid)
        ideas.append({"id": idea.id, "title": idea.title, "status": idea.status, "submitter": idea.submitter,
                      "department": idea.department, "created_at": idea.created_at,
                      "weighted_score": ev.weighted_score if ev else None,
                      "value_summary": ((ev.report or {}).get("value_assessment") or {}).get("summary") if ev else None})
    history = session.exec(select(HistoryEvent).where(HistoryEvent.idea_id == p.id).order_by(HistoryEvent.id)).all()
    return {
        "problem": {**P.problem_summary(session, p, user), "affected": p.affected, "frequency": p.frequency,
                    "impact": p.impact, "evidence": p.evidence, "ai_check": p.ai_check},
        "ideas": ideas, "hidden_ideas": hidden,
        "validations": P.validations(session, p.id),
        "attachments": [file_public(a) for a in P.evidence_files(session, p.id)],
        "history": history,
        "can_validate": P.can_validate_problem(session, user, p),
        "can_support": not P.is_filer(user, p) and works_with_ideas(user),
        "can_propose": user.has(Role.EMP),
        "is_filer": P.is_filer(user, p),
        "visibility": P.visibility_mode(session),
    }


@router.post("/problems/{problem_id}/support")
def toggle_support(problem_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """'Me too': the person has the same problem. Toggles."""
    p = get_problem(session, user, problem_id)
    if P.is_filer(user, p):
        raise HTTPException(409, "You filed this problem")
    s = list(p.supporters or [])
    on = user.id not in s
    s = s + [user.id] if on else [x for x in s if x != user.id]
    p.supporters, p.updated_at = s, utcnow()
    session.add(p)
    audit(session, "problem_support", user.name, actor_id=user.id, idea_id=p.id,
          note="Has this problem too." if on else "Removed their 'me too'.")
    session.commit()
    return {"supporters": len(s), "i_support": on}


@router.post("/problems/{problem_id}/validation", status_code=201)
def validate_problem(problem_id: str, body: ValidationIn, bg: BackgroundTasks, user: Actor = Depends(current_user),
                     session: Session = Depends(get_session)):
    """An authorised person records validation evidence about the problem (not an approval). Linked ideas that are
    still before a decision are re-assessed, and the AI problem check runs again."""
    p = get_problem(session, user, problem_id)
    if not P.can_validate_problem(session, user, p):
        raise HTTPException(403, "Only a reviewer, specialist, department head, leadership or the filer's reporting "
                                 "manager (not the filer) can validate a problem")
    session.add(ProblemValidation(problem_id=p.id, idea_id=None, revision=0, status=body.status, source=body.source,
                                  note=body.note.strip(), actor_id=user.id, actor_name=user.name,
                                  actor_role=user.role_label))
    p.updated_at = utcnow()
    session.add(p)
    session.commit()  # before re-assessing, so the new runs' frozen context includes this record
    redo = reassess_linked(session, bg, p.id)
    audit(session, "validation", user.name, actor_id=user.id, idea_id=p.id,
          note=f"Problem validation: {body.status.replace('_', ' ')} ({body.source.replace('_', ' ')}). {body.note.strip()[:300]}"
               + (f" Re-assessing linked idea(s): {', '.join(redo)}." if redo else ""))
    session.commit()
    bg.add_task(P.run_problem_check, engine, user.tenant_id, p.id)
    return problem_detail(p.id, user, session)


@router.post("/problems/{problem_id}/status")
def set_problem_status(problem_id: str, body: dict, user: Actor = Depends(current_user),
                       session: Session = Depends(get_session)):
    """Mark a problem solved or closed (filer, validators) or reopen it."""
    p = get_problem(session, user, problem_id)
    status = (body or {}).get("status")
    if status not in ("open", "solved", "closed"):
        raise HTTPException(422, "status must be open, solved or closed")
    if not (P.is_filer(user, p) or P.can_validate_problem(session, user, p)):
        raise HTTPException(403, "Only the filer or a validator can change the problem's status")
    old, p.status, p.updated_at = p.status, status, utcnow()
    session.add(p)
    audit(session, "problem_status", user.name, actor_id=user.id, idea_id=p.id, from_status=old, to_status=status)
    session.commit()
    return problem_detail(p.id, user, session)


def check_linkable(session: Session, user: Actor, ids: List[str]) -> list[ProblemStatement]:
    out = []
    for pid in dict.fromkeys(ids or []):
        p = session.get(ProblemStatement, pid)
        if not p or not P.can_view_problem(session, user, p):
            raise HTTPException(422, f"Problem {pid} is not available")
        if p.status == "closed":
            raise HTTPException(422, f"Problem {pid} is closed; reopen it before linking ideas")
        out.append(p)
    return out


@router.post("/ideas/{idea_id}/problems")
def link_idea(idea_id: str, body: LinkIn, bg: BackgroundTasks, user: Actor = Depends(current_user),
              session: Session = Depends(get_session)):
    """Link an existing idea (e.g. one submitted before the problem-first flow) to problem statements."""
    from .ideas import detail, get_idea, schedule_evaluation
    idea = get_idea(session, idea_id, user)
    if not (is_submitter(user, idea) or is_line_manager(user, idea) or user.has(Role.REV, Role.DEP, Role.LDR)):
        raise HTTPException(403, "Only the contributor, their manager, a reviewer, department head or leadership can "
                                 "link problems")
    added = [p.id for p in check_linkable(session, user, body.problem_ids) if P.link(session, user, idea.id, p.id)]
    if added:
        audit(session, "link", user.name, actor_id=user.id, idea_id=idea.id, revision=idea.revision,
              note=f"Linked to problem statement(s) {', '.join(added)}.")
        for pid in added:
            audit(session, "link", user.name, actor_id=user.id, idea_id=pid, note=f"Idea {idea.id} linked: {idea.title}")
        session.commit()
        if idea.status in Status.PRE_APPROVAL:
            schedule_evaluation(session, bg, idea)
    return detail(idea_id, user, session)


@router.delete("/ideas/{idea_id}/problems/{problem_id}")
def unlink_idea(idea_id: str, problem_id: str, bg: BackgroundTasks, user: Actor = Depends(current_user),
                session: Session = Depends(get_session)):
    from ..models import IdeaProblem
    from .ideas import detail, get_idea, schedule_evaluation
    idea = get_idea(session, idea_id, user)
    if not (is_submitter(user, idea) or is_line_manager(user, idea) or user.has(Role.REV, Role.DEP, Role.LDR)):
        raise HTTPException(403, "Only the contributor, their manager, a reviewer, department head or leadership can "
                                 "unlink problems")
    links = session.exec(select(IdeaProblem).where(IdeaProblem.idea_id == idea_id)).all()
    row = next((x for x in links if x.problem_id == problem_id), None)
    if not row:
        raise HTTPException(404, "This idea is not linked to that problem")
    if len(links) == 1 and problem_first_required():
        raise HTTPException(409, "An idea must stay linked to at least one problem statement")
    session.delete(row)
    audit(session, "link", user.name, actor_id=user.id, idea_id=idea.id, revision=idea.revision,
          note=f"Unlinked from problem statement {problem_id}.")
    session.commit()
    if idea.status in Status.PRE_APPROVAL:
        schedule_evaluation(session, bg, idea)
    return detail(idea_id, user, session)
