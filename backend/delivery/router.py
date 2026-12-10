"""REST API for delivery tracking and verified impact. Mounted by the core app at /api/delivery.

Every route resolves the signed-in user server-side. Only an authorised approver assigns the
lead owner; only the owner edits the plan, milestones, metrics and actuals; only an independent
verifier accepts actuals; unverified values never enter verified totals.
"""
import os
import statistics
from collections import Counter, defaultdict
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.auth import Actor, current_user, hidden_idea_ids
from app.models import Decision, Idea, ReviewAssignment, Status, utcnow

from . import ideas
from .db import get_session
from .impact import (
    SUPERSEDED, baseline_status, improvement, initiative_view, latest, outcome_view, target_status,
)
from .models import (
    ACHIEVEMENT_ORDER, ACHIEVEMENT_STAGES, BASELINE_STATUSES, OUTCOME_CATEGORIES, BaselineIn, CompleteIn, EvidenceIn,
    Health, ImpactMetric, ImpactMetricCreate, Initiative, InitiativeCreate, InitiativeOutcome, InitiativeOutcomeCreate,
    InitiativeUpdate, Measurement, MeasurementCreate, MetricPatch, Milestone, MilestoneCreate, MilestonePatch,
    MilestoneStatus, ReviewEvent, StatusUpdate, StatusUpdateCreate, TargetReviewIn, Verification, VerifyIn,
)

router = APIRouter(tags=["delivery"])
SIMULATION_LABEL = "Simulated demo data: all people, figures and evidence are fictional."
VERIFY_OVERDUE_DAYS = int(os.getenv("VERIFY_OVERDUE_DAYS", "14"))  # provisional, not an approved company rule


def today() -> date:
    # TRACKING_TODAY lets the demo freeze "today" so overdue flags are reproducible.
    override = os.getenv("TRACKING_TODAY")
    return date.fromisoformat(override) if override else date.today()


def _get(session: Session, model, obj_id: int):
    obj = session.get(model, obj_id)
    if not obj:
        raise HTTPException(404, f"{model.__name__} {obj_id} not found")
    return obj


def _ids(i: Initiative) -> list[str]:
    return [s for s in i.source_idea_ids.split(",") if s]


def _visible(session: Session, actor: Actor, i: Initiative, hidden: Optional[set] = None) -> bool:
    hidden = hidden_idea_ids(session, actor) if hidden is None else hidden
    return not (set(_ids(i)) & hidden)


def _initiative(session: Session, actor: Actor, initiative_id: int) -> Initiative:
    i = _get(session, Initiative, initiative_id)
    if not _visible(session, actor, i):
        raise HTTPException(404, f"Initiative {initiative_id} not found")
    return i


def _require_owner(actor: Actor, i: Initiative) -> None:
    if actor.id != i.owner_id:
        raise HTTPException(403, f"Only the lead owner ({i.owner or 'unassigned'}) can edit this initiative")


def _event(session: Session, i: Initiative, subject: str, subject_id: int, action: str, actor: Actor,
           comment: str = "", evidence_ref: str = "") -> None:
    """Append-only review history (verification, evidence, baseline and target decisions)."""
    session.add(ReviewEvent(initiative_id=i.id, subject=subject, subject_id=subject_id, action=action,
                            comment=comment or "", evidence_ref=evidence_ref or "", actor=actor.name, actor_id=actor.id))


def _may_verify(actor: Actor, i: Initiative, reporter_id: Optional[str], metric: Optional[ImpactMetric] = None) -> tuple[bool, str]:
    """Authorised and independent: never the owner or the reporter. The metric's designated verifier counts as
    authorised (they were checked as authorised and independent when designated)."""
    ok, why = ideas.can_verify(actor, i.owner_id, reporter_id)
    if not ok and metric is not None and metric.verifier_id and actor.id == metric.verifier_id \
            and actor.id not in {i.owner_id, reporter_id}:
        return True, ""
    return ok, why


def _can_review_target(session: Session, actor: Actor, i: Initiative) -> bool:
    from app.auth import is_line_manager
    from app.models import Role
    if actor.id == i.owner_id:
        return False
    return actor.has(Role.DEP, Role.LDR) or any(is_line_manager(actor, ideas.load(session, x)) for x in _ids(i))


def _view(session: Session, actor: Actor, i: Initiative, detail: bool = False) -> dict:
    v = initiative_view(i, today(), detail=detail)
    v["can_edit"] = actor.id == i.owner_id
    v["can_reassign"] = all(ideas.can_assign_owner(session, actor, ideas.load(session, x))[0] for x in _ids(i))
    v["idea_statuses"] = {x: ideas.idea_status(session, x) for x in _ids(i)}
    if detail:
        v["can_review_target"] = _can_review_target(session, actor, i)
        by_id = {m.id: m for m in i.metrics}
        for m in v["metrics"]:
            for x in m["measurements"]:
                x["can_verify"] = x["verification"] == "unverified" and _may_verify(actor, i, x["reported_by_id"], by_id.get(m["id"]))[0]
        for o in v["outcomes"]:
            o["can_verify"] = o["status"] == "unverified" and _may_verify(actor, i, o["reported_by_id"])[0]
        v["review_history"] = [
            {"id": e.id, "subject": e.subject, "subject_id": e.subject_id, "action": e.action, "comment": e.comment,
             "evidence_ref": e.evidence_ref, "actor": e.actor, "at": e.at.isoformat()}
            for e in session.exec(select(ReviewEvent).where(ReviewEvent.initiative_id == i.id)
                                  .order_by(ReviewEvent.at.desc(), ReviewEvent.id.desc())).all()
        ]
    return v


def _tracked_ids(session: Session) -> set[str]:
    out: set[str] = set()
    for ids_csv in session.exec(select(Initiative.source_idea_ids)).all():
        out.update(x for x in ids_csv.split(",") if x)
    return out


@router.get("/approved-ideas")
def approved_ideas(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Approved ideas (permitted), flagged with whether they already have an initiative and an owner."""
    tracked, hidden = _tracked_ids(session), hidden_idea_ids(session, user)
    rows = session.exec(select(Idea).where(Idea.status == Status.APPROVED).order_by(Idea.id)).all()
    return [{"id": r.id, "title": r.title, "department": r.department, "tracked": r.id in tracked,
             "assignment_needed": r.id not in tracked, "can_assign": ideas.can_assign_owner(session, user, r)[0]}
            for r in rows if r.id not in hidden]


@router.get("/initiatives")
def list_initiatives(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    hidden = hidden_idea_ids(session, user)
    return [_view(session, user, i) for i in session.exec(select(Initiative).order_by(Initiative.id)).all()
            if _visible(session, user, i, hidden)]


@router.post("/initiatives", status_code=201)
def create_initiative(body: InitiativeCreate, user: Actor = Depends(current_user),
                      session: Session = Depends(get_session)):
    """Authorised approver assigns one lead owner, contributors, target date and resource note."""
    ids = list(dict.fromkeys(s.strip() for s in body.source_idea_ids.split(",") if s.strip()))
    if not ids:
        raise HTTPException(422, "At least one source idea is required")
    tracked = _tracked_ids(session)
    for idea_id in ids:
        idea = ideas.load(session, idea_id, user)
        if idea.status != Status.APPROVED:
            raise HTTPException(409, f"{idea_id} is not Approved (status: {idea.status})")
        if idea_id in tracked:
            raise HTTPException(409, f"{idea_id} is already tracked by another initiative")
        ok, why = ideas.can_assign_owner(session, user, idea)
        if not ok:
            raise HTTPException(403, why)
    owner = ideas.user(session, body.owner_id)
    data = body.model_dump()
    data["source_idea_ids"] = ",".join(ids)
    obj = Initiative(**data, owner=owner.name, assigned_by=user.name)
    session.add(obj)
    ideas.log(session, ids, "ownership", user, f"Lead owner {owner.name} assigned"
              + (f"; contributors: {body.contributors}" if body.contributors else "")
              + (f"; resources: {body.resource_note}" if body.resource_note else "")
              + (f"; target {body.target_date}" if body.target_date else ""))
    session.commit()
    session.refresh(obj)
    return _view(session, user, obj, detail=True)


@router.get("/initiatives/{initiative_id}")
def get_initiative(initiative_id: int, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    return _view(session, user, _initiative(session, user, initiative_id), detail=True)


@router.patch("/initiatives/{initiative_id}")
def update_initiative(initiative_id: int, body: InitiativeUpdate, user: Actor = Depends(current_user),
                      session: Session = Depends(get_session)):
    obj = _initiative(session, user, initiative_id)
    changes = body.model_dump(exclude_unset=True)
    new_owner = changes.pop("owner_id", None)
    if new_owner and new_owner != obj.owner_id:
        for x in _ids(obj):
            ok, why = ideas.can_assign_owner(session, user, ideas.load(session, x))
            if not ok:
                raise HTTPException(403, why)
        owner = ideas.user(session, new_owner)
        ideas.log(session, _ids(obj), "ownership", user, f"Lead owner changed from {obj.owner} to {owner.name}")
        obj.owner_id, obj.owner = owner.id, owner.name
    if changes:
        _require_owner(user, obj)
        for k, v in changes.items():
            setattr(obj, k, v)
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return _view(session, user, obj, detail=True)


@router.post("/initiatives/{initiative_id}/start")
def start(initiative_id: int, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Approved -> In Implementation: owner, at least one dated milestone, and a target with a baseline
    (or a documented reason the baseline is unavailable)."""
    i = _initiative(session, user, initiative_id)
    _require_owner(user, i)
    if i.stage != "planning":
        raise HTTPException(409, "Implementation has already started")
    missing = []
    if not i.milestones:
        missing.append("at least one dated milestone")
    if not i.metrics:
        missing.append("at least one benefit metric with a target")
    for m in i.metrics:
        bs = baseline_status(m)
        if bs == "measuring":
            missing.append(f"the baseline measurement for '{m.name}' (finish it before the solution changes the process)")
        elif bs == "not_established":
            missing.append(f"a baseline or the reason it is unavailable for '{m.name}'")
    if missing:
        raise HTTPException(409, "Cannot start yet: add " + "; ".join(missing))
    i.stage, i.started_at = "in_implementation", utcnow()
    i.start_date = i.start_date or today()
    session.add(i)
    ideas.move(session, _ids(i), {Status.APPROVED}, Status.IN_IMPLEMENTATION, user,
               f"Implementation started by owner {i.owner}")
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/initiatives/{initiative_id}/complete")
def complete(initiative_id: int, body: CompleteIn, user: Actor = Depends(current_user),
             session: Session = Depends(get_session)):
    """In Implementation -> Implemented once every milestone is done, with a completion note."""
    i = _initiative(session, user, initiative_id)
    _require_owner(user, i)
    if i.stage != "in_implementation":
        raise HTTPException(409, "Start implementation first" if i.stage == "planning" else "Already implemented")
    open_ms = [m.title for m in i.milestones if m.status != MilestoneStatus.done]
    if open_ms:
        raise HTTPException(409, "Required milestones are not complete: " + "; ".join(open_ms))
    i.stage, i.completed_at, i.completion_note, i.health = "implemented", utcnow(), body.note, Health.completed
    session.add(i)
    ideas.move(session, _ids(i), {Status.IN_IMPLEMENTATION}, Status.IMPLEMENTED, user, f"Completed: {body.note}")
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/initiatives/{initiative_id}/milestones", status_code=201)
def add_milestone(initiative_id: int, body: MilestoneCreate, user: Actor = Depends(current_user),
                  session: Session = Depends(get_session)):
    i = _initiative(session, user, initiative_id)
    _require_owner(user, i)
    m = Milestone(**body.model_dump(), initiative_id=initiative_id)
    session.add(m)
    ideas.log(session, _ids(i), "milestone", user, f"Milestone added: {body.title} (due {body.due_date})")
    session.commit()
    session.refresh(m)
    return m


@router.patch("/milestones/{milestone_id}")
def update_milestone(milestone_id: int, body: MilestonePatch, user: Actor = Depends(current_user),
                     session: Session = Depends(get_session)):
    m = _get(session, Milestone, milestone_id)
    i = _initiative(session, user, m.initiative_id)
    _require_owner(user, i)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(m, k, v)
    if changes.get("status") == MilestoneStatus.done and not m.completed_on:
        m.completed_on = today()
    if m.status != MilestoneStatus.done:
        m.completed_on = None
    session.add(m)
    if "status" in changes:
        ideas.log(session, _ids(i), "milestone", user, f"Milestone '{m.title}' -> {m.status.value}")
    session.commit()
    session.refresh(m)
    return m


@router.post("/initiatives/{initiative_id}/updates", status_code=201)
def add_update(initiative_id: int, body: StatusUpdateCreate, user: Actor = Depends(current_user),
               session: Session = Depends(get_session)):
    """A progress/blocker update also sets the initiative's reported health."""
    i = _initiative(session, user, initiative_id)
    _require_owner(user, i)
    u = StatusUpdate(health=body.health, note=body.note, on=body.on, author=user.name, initiative_id=initiative_id)
    i.health = body.health
    session.add_all([u, i])
    session.commit()
    session.refresh(u)
    return u


def _apply_baseline(m: ImpactMetric, b: BaselineIn) -> None:
    """Validate and apply one of the baseline situations. Never invents a baseline: a missing value stays missing."""
    st = b.status
    if st not in BASELINE_STATUSES:
        raise HTTPException(422, f"Unknown baseline status '{st}'")
    if st == "established":
        if b.value is None:
            raise HTTPException(422, "An established baseline needs its measured value")
        if not b.evidence_ref.strip():
            raise HTTPException(422, "Give the evidence for the baseline (a report, log or survey reference)")
    if st == "new_zero":
        if b.value not in (None, 0):
            raise HTTPException(422, "A new-metric baseline is zero by definition")
        if not b.reason.strip():
            raise HTTPException(422, "Explain why zero is a real baseline (the metric did not exist before)")
    if st == "measuring" and not b.task.strip():
        raise HTTPException(422, "Describe the baseline measurement task (what is measured, how and for how long)")
    if st == "unavailable" and not b.reason.strip():
        raise HTTPException(422, "Record the reason the baseline cannot be established")
    m.baseline_status = st
    m.baseline = b.value if st == "established" else (0.0 if st == "new_zero" else None)
    m.baseline_period = b.period if st in ("established", "new_zero") else m.baseline_period if st == "measuring" else ""
    if st in ("established", "new_zero"):
        m.evidence_ref = b.evidence_ref
    m.baseline_unavailable_reason = b.reason if st == "unavailable" else None
    m.baseline_note = b.reason if st == "new_zero" else ""
    if st == "measuring":
        m.baseline_task, m.baseline_task_due = b.task, b.task_due
    elif b.task:
        m.baseline_task = b.task  # keep the record of how the baseline was measured


def _check_plan(session: Session, i: Initiative, m: ImpactMetric) -> None:
    if m.outcome_category not in OUTCOME_CATEGORIES:
        raise HTTPException(422, f"Unknown outcome category '{m.outcome_category}'")
    if m.direction == "target" and m.target_max is not None and m.target_max < m.planned:
        raise HTTPException(422, "The upper end of the target range must not be below the target")
    if m.verifier_id:
        if m.verifier_id == i.owner_id:
            raise HTTPException(422, "The implementation owner cannot verify their own results; choose an independent verifier")
        from app.auth import actor_from
        v = ideas.user(session, m.verifier_id)
        if not ideas.can_verify(actor_from(v), i.owner_id, None)[0]:
            raise HTTPException(422, f"{v.name} is not authorised to verify results (reviewer, department head, leadership or finance specialist)")
        m.verifier = v.name
    else:
        m.verifier = ""


def _single_primary(i: Initiative, m: ImpactMetric) -> None:
    if m.is_primary:
        for other in i.metrics:
            if other is not m and other.is_primary:
                other.is_primary = False


@router.post("/initiatives/{initiative_id}/metrics", status_code=201)
def add_metric(initiative_id: int, body: ImpactMetricCreate, user: Actor = Depends(current_user),
               session: Session = Depends(get_session)):
    """Measurement plan for one metric (several per initiative). The target starts as 'proposed'."""
    i = _initiative(session, user, initiative_id)
    _require_owner(user, i)
    if body.drives_roi and any(m.drives_roi for m in i.metrics):
        raise HTTPException(409, "This initiative already has an ROI scenario metric")
    data = body.model_dump()
    if data.get("kind") == "financial" and data.get("outcome_category") == "operational":
        data["outcome_category"] = "financial"
    m = ImpactMetric(**data, initiative_id=initiative_id, target_status="proposed")
    if body.baseline_status:
        _apply_baseline(m, BaselineIn(status=body.baseline_status, value=body.baseline, period=body.baseline_period,
                                      evidence_ref=body.evidence_ref, task=body.baseline_task, task_due=body.baseline_task_due,
                                      reason=body.baseline_unavailable_reason or body.baseline_note or ""))
    elif body.baseline is not None:
        _apply_baseline(m, BaselineIn(status="established", value=body.baseline, period=body.baseline_period,
                                      evidence_ref=body.evidence_ref))
    elif (body.baseline_unavailable_reason or "").strip():
        m.baseline_status = "unavailable"
    else:
        raise HTTPException(422, "Give a baseline, start a baseline measurement task, or document why it is unavailable")
    _check_plan(session, i, m)
    if not i.metrics:
        m.is_primary = True
    session.add(m)
    i.metrics.append(m)
    _single_primary(i, m)
    session.flush()
    _event(session, i, "metric", m.id, "plan_proposed", user,
           f"{m.name}: target {m.planned:g} {m.unit}; baseline: {BASELINE_STATUSES[baseline_status(m)]}", m.evidence_ref)
    session.commit()
    session.refresh(m)
    return m


@router.patch("/metrics/{metric_id}")
def update_metric(metric_id: int, body: MetricPatch, user: Actor = Depends(current_user),
                  session: Session = Depends(get_session)):
    """Owner edits the plan. Changing the target, direction or method sends an agreed target back to 'proposed'."""
    m = _get(session, ImpactMetric, metric_id)
    i = _initiative(session, user, m.initiative_id)
    _require_owner(user, i)
    changes = body.model_dump(exclude_unset=True)
    material = {"planned", "target_max", "direction", "measurement_method", "unit"}
    reopened = any(k in material and getattr(m, k) != v for k, v in changes.items()) and target_status(m) != "proposed"
    for k, v in changes.items():
        setattr(m, k, v)
    _check_plan(session, i, m)
    _single_primary(i, m)
    if reopened:
        m.target_status, m.target_approved_by, m.target_approved_at = "proposed", None, None
    session.add(m)
    _event(session, i, "metric", m.id, "plan_changed", user,
           ", ".join(sorted(changes)) + ("; target needs approval again" if reopened else ""))
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/metrics/{metric_id}/baseline")
def set_baseline(metric_id: int, body: BaselineIn, user: Actor = Depends(current_user),
                 session: Session = Depends(get_session)):
    """Record the baseline (A: exists with evidence, B: measurement task, C: genuine new-metric zero,
    D: unavailable with reason). Locked once a result has been verified against it."""
    m = _get(session, ImpactMetric, metric_id)
    i = _initiative(session, user, m.initiative_id)
    _require_owner(user, i)
    if any(x.verification == Verification.verified for x in m.measurements):
        raise HTTPException(409, "The baseline is locked: a result has already been verified against it")
    before = baseline_status(m)
    _apply_baseline(m, body)
    if target_status(m) == "approved" and (before != m.baseline_status or body.status == "established"):
        m.target_status = "provisional"  # the agreed target must be re-confirmed against the new baseline
    session.add(m)
    _event(session, i, "metric", m.id, "baseline", user,
           f"{BASELINE_STATUSES[m.baseline_status]}" + (f": {m.baseline:g} {m.unit}" if m.baseline is not None else "")
           + (f" ({body.reason or body.task})" if (body.reason or body.task) else ""), body.evidence_ref)
    ideas.log(session, _ids(i), "verification", user, f"Baseline for '{m.name}': {BASELINE_STATUSES[m.baseline_status]}")
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/metrics/{metric_id}/measurements", status_code=201)
def add_measurement(metric_id: int, body: MeasurementCreate, user: Actor = Depends(current_user),
                    session: Session = Depends(get_session)):
    """Owner reports an actual with its period and evidence; it stays unverified until checked."""
    metric = _get(session, ImpactMetric, metric_id)
    i = _initiative(session, user, metric.initiative_id)
    _require_owner(user, i)
    if not body.evidence_ref.strip() or not body.period.strip():
        raise HTTPException(422, "An actual needs its comparable period and an evidence reference")
    dup = [m for m in metric.measurements if m.period.strip().lower() == body.period.strip().lower()
           and m.verification not in SUPERSEDED]
    if dup:
        raise HTTPException(409, f"Duplicate benefit count: '{metric.name}' already has an actual for {body.period}. "
                                 "Revise it by having the verifier return it first.")
    m = Measurement(**body.model_dump(), metric_id=metric_id, reported_by=user.name, reported_by_id=user.id)
    session.add(m)
    ideas.log(session, _ids(i), "verification", user,
              f"Actual reported for '{metric.name}': {body.value:g} {metric.unit} ({body.period}), evidence "
              f"{body.evidence_ref}. Awaiting independent verification.")
    session.flush()
    _event(session, i, "measurement", m.id, "reported", user,
           f"{metric.name}: {body.value:g} {metric.unit} ({body.period})" + (f". {body.note}" if body.note else ""),
           body.evidence_ref)
    session.commit()
    session.refresh(m)
    return m


DECISIONS = {"verify": Verification.verified, "reject": Verification.rejected,
             "request_evidence": Verification.needs_evidence, "return": Verification.returned}
DECISION_WORDS = {"verify": "Verified", "reject": "Rejected", "request_evidence": "More evidence requested for",
                  "return": "Returned for correction"}


def _decision(body: VerifyIn) -> str:
    d = body.decision or ("verify" if body.accept else "return" if body.accept is not None else None)
    if d not in DECISIONS:
        raise HTTPException(422, "Choose a decision: verify, reject, request_evidence or return")
    if d != "verify" and not body.note.strip():
        raise HTTPException(422, "Give a reason when you do not verify a result")
    return d


@router.post("/measurements/{measurement_id}/verify")
def verify(measurement_id: int, body: VerifyIn, user: Actor = Depends(current_user),
           session: Session = Depends(get_session)):
    """Independent verifier verifies, rejects, asks for more evidence or returns a result for correction.
    Verifying evidence for an Implemented initiative moves its ideas to Impact Verified (existing lifecycle)."""
    m = _get(session, Measurement, measurement_id)
    metric = _get(session, ImpactMetric, m.metric_id)
    i = _initiative(session, user, metric.initiative_id)
    ok, why = _may_verify(user, i, m.reported_by_id, metric)
    if not ok:
        raise HTTPException(403, why)
    if m.verification != Verification.unverified:
        raise HTTPException(409, "Waiting for the owner to add evidence" if m.verification == Verification.needs_evidence
                            else f"Already {m.verification.value}")
    d = _decision(body)
    if d == "verify" and not (m.evidence_ref or "").strip():
        raise HTTPException(422, "A result cannot be verified without evidence")
    m.verification = DECISIONS[d]
    m.verified_by, m.verified_by_id, m.verified_at, m.verification_note = user.name, user.id, utcnow(), body.note or None
    session.add(m)
    _event(session, i, "measurement", m.id, d, user, body.note, m.evidence_ref)
    ideas.log(session, _ids(i), "verification", user,
              f"{DECISION_WORDS[d]} actual for '{metric.name}' ({m.period}): {m.value:g} "
              f"{metric.unit}." + (f" {body.note}" if body.note else ""))
    if d == "verify" and i.stage == "implemented":
        ideas.move(session, _ids(i), {Status.IMPLEMENTED}, Status.IMPACT_VERIFIED, user,
                   f"Impact verified by {user.name} (independent of owner {i.owner})")
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/measurements/{measurement_id}/evidence")
def add_measurement_evidence(measurement_id: int, body: EvidenceIn, user: Actor = Depends(current_user),
                             session: Session = Depends(get_session)):
    """Owner adds evidence the verifier asked for; earlier references are kept, and it goes back for verification."""
    m = _get(session, Measurement, measurement_id)
    metric = _get(session, ImpactMetric, m.metric_id)
    i = _initiative(session, user, metric.initiative_id)
    _require_owner(user, i)
    if m.verification not in (Verification.needs_evidence, Verification.unverified):
        raise HTTPException(409, f"This result is {m.verification.value}; report a corrected result instead")
    m.evidence_ref = "; ".join(x for x in (m.evidence_ref, body.evidence_ref.strip()) if x)
    m.verification = Verification.unverified
    session.add(m)
    _event(session, i, "measurement", m.id, "evidence_added", user, body.note, body.evidence_ref)
    session.commit()
    return _view(session, user, i, detail=True)


# ---------- Outcomes beyond metrics: POC, feasibility, learning ----------
@router.post("/initiatives/{initiative_id}/outcomes", status_code=201)
def add_outcome(initiative_id: int, body: InitiativeOutcomeCreate, user: Actor = Depends(current_user),
                session: Session = Depends(get_session)):
    """Owner records an outcome (e.g. working POC, hypothesis tested, lessons learned). It claims no financial value
    and stays 'awaiting verification' until an independent reviewer checks its evidence."""
    i = _initiative(session, user, initiative_id)
    _require_owner(user, i)
    if body.category not in OUTCOME_CATEGORIES:
        raise HTTPException(422, f"Unknown outcome category '{body.category}'")
    if body.achievement_stage and body.achievement_stage not in ACHIEVEMENT_STAGES:
        raise HTTPException(422, f"Unknown achievement stage '{body.achievement_stage}'")
    o = InitiativeOutcome(**body.model_dump(), initiative_id=initiative_id, reported_by=user.name, reported_by_id=user.id)
    session.add(o)
    session.flush()
    _event(session, i, "outcome", o.id, "reported", user, o.title, o.evidence_ref)
    ideas.log(session, _ids(i), "verification", user, f"Outcome recorded ({OUTCOME_CATEGORIES[o.category]}): {o.title}")
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/outcomes/{outcome_id}/evidence")
def add_outcome_evidence(outcome_id: int, body: EvidenceIn, user: Actor = Depends(current_user),
                         session: Session = Depends(get_session)):
    o = _get(session, InitiativeOutcome, outcome_id)
    i = _initiative(session, user, o.initiative_id)
    _require_owner(user, i)
    if o.status not in ("needs_evidence", "unverified"):
        raise HTTPException(409, f"This outcome is {o.status}; record a corrected outcome instead")
    o.evidence_ref = "; ".join(x for x in (o.evidence_ref, body.evidence_ref.strip()) if x)
    o.status = "unverified"
    session.add(o)
    _event(session, i, "outcome", o.id, "evidence_added", user, body.note, body.evidence_ref)
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/outcomes/{outcome_id}/verify")
def verify_outcome(outcome_id: int, body: VerifyIn, user: Actor = Depends(current_user),
                   session: Session = Depends(get_session)):
    """Independent check of an outcome. A verified outcome that claims an achievement stage confirms that stage
    (never automatically). 'Implemented' needs the initiative implemented; 'Business impact verified' needs at
    least one verified metric result."""
    o = _get(session, InitiativeOutcome, outcome_id)
    i = _initiative(session, user, o.initiative_id)
    ok, why = _may_verify(user, i, o.reported_by_id)
    if not ok:
        raise HTTPException(403, why)
    if o.status != "unverified":
        raise HTTPException(409, "Waiting for the owner to add evidence" if o.status == "needs_evidence" else f"Already {o.status}")
    d = _decision(body)
    if d == "verify":
        if not (o.evidence_ref or "").strip():
            raise HTTPException(422, "Evidence required: an outcome cannot be verified without evidence")
        if o.achievement_stage == "implemented" and i.stage != "implemented":
            raise HTTPException(409, "The initiative is not implemented yet")
        if o.achievement_stage == "impact_verified" and not any(
                latest(m, verified_only=True) is not None for m in i.metrics):
            raise HTTPException(409, "Business impact needs at least one verified metric result first")
    o.status = DECISIONS[d].value
    o.verified_by, o.verified_by_id, o.verified_at, o.verification_note = user.name, user.id, utcnow(), body.note or None
    session.add(o)
    _event(session, i, "outcome", o.id, d, user, body.note, o.evidence_ref)
    if d == "verify" and o.achievement_stage:
        cur = ACHIEVEMENT_ORDER.index(i.achievement_stage) if i.achievement_stage in ACHIEVEMENT_ORDER else -1
        if ACHIEVEMENT_ORDER.index(o.achievement_stage) > cur:
            i.achievement_stage = o.achievement_stage
            session.add(i)
            ideas.log(session, _ids(i), "verification", user,
                      f"Achievement stage confirmed: {ACHIEVEMENT_STAGES[o.achievement_stage]} ({o.title})")
    ideas.log(session, _ids(i), "verification", user, f"{DECISION_WORDS[d]} outcome '{o.title}'."
              + (f" {body.note}" if body.note else ""))
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/metrics/{metric_id}/approve-target")
def approve_target(metric_id: int, body: Optional[TargetReviewIn] = None, user: Actor = Depends(current_user),
                   session: Session = Depends(get_session)):
    """The reviewer (reporting manager, department head or leadership, never the owner) confirms the target and the
    measurement method: 'approve' commits it; 'provisional' accepts it as a working target while data is missing.
    A target can only be approved once the baseline is established, a genuine zero, or recorded as unavailable."""
    body = body or TargetReviewIn()
    metric = _get(session, ImpactMetric, metric_id)
    i = _initiative(session, user, metric.initiative_id)
    if user.id == i.owner_id:
        raise HTTPException(403, "The implementation owner cannot approve their own target")
    if not _can_review_target(session, user, i):
        raise HTTPException(403, "Only the reporting manager, a department head or leadership can approve a target")
    if body.decision not in ("approve", "provisional"):
        raise HTTPException(422, "Decision must be approve or provisional")
    ts, bs = target_status(metric), baseline_status(metric)
    if ts == "approved":
        raise HTTPException(409, "This target is already approved")
    if body.decision == "approve" and bs in ("measuring", "not_established"):
        raise HTTPException(409, "The baseline is not established yet: the target can only be provisional")
    if body.decision == "provisional" and ts == "provisional":
        raise HTTPException(409, "This target is already provisional")
    metric.target_status = "approved" if body.decision == "approve" else "provisional"
    metric.target_review_note = body.note or None
    if body.decision == "approve":
        metric.target_approved_by, metric.target_approved_at = user.name, utcnow()
    session.add(metric)
    caveat = " Authorised without a baseline: an improvement cannot be verified." if bs == "unavailable" and body.decision == "approve" else ""
    _event(session, i, "metric", metric.id, f"target_{metric.target_status}", user, (body.note or "") + caveat)
    ideas.log(session, _ids(i), "verification", user,
              f"Target {metric.target_status} for '{metric.name}': {metric.planned:g} {metric.unit} "
              f"({metric.target_period or 'period not set'}); method: {metric.measurement_method or 'not stated'}.{caveat}")
    session.commit()
    return _view(session, user, i, detail=True)


@router.get("/initiatives/{initiative_id}/measurement-suggestions")
def measurement_suggestions(initiative_id: int, user: Actor = Depends(current_user),
                            session: Session = Depends(get_session)):
    """Suggestions only (never results): metric ideas, baseline methods, target approaches, evidence to collect,
    measurement risks and questions. Taken from the idea's existing AI assessment where there is one, plus
    built-in templates. Nothing is stored, approved or verified by this."""
    from .suggest import suggestions
    i = _initiative(session, user, initiative_id)
    return suggestions(session, i)


@router.get("/data-quality")
def data_quality(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Administration / data quality view (analytics spec section 4): gaps that make numbers unreliable.
    Overdue thresholds are provisional until the company approves its own."""
    from app.models import Role
    if not user.has(Role.LDR, Role.DEP):  # administrators see no idea records (master prompt)
        raise HTTPException(403, "Only department heads or leadership can view data quality")
    t = today()
    hidden = hidden_idea_ids(session, user)
    tracked = _tracked_ids(session)
    approved = [x for x in session.exec(select(Idea)).all()
                if x.id not in hidden and x.status in Status.POST_APPROVAL]
    inits = [i for i in session.exec(select(Initiative)).all() if _visible(session, user, i, hidden)]
    issues = []
    for x in approved:
        if x.id not in tracked:
            issues.append({"kind": "missing_owner", "ref": x.id, "detail": f"{x.title}: approved but no owner or initiative"})
    for i in inits:
        for m in i.metrics:
            bs = baseline_status(m)
            if bs not in ("established", "new_zero"):
                issues.append({"kind": "missing_baseline", "ref": f"initiative {i.id}",
                               "detail": f"{m.name}: {BASELINE_STATUSES[bs].lower()}"
                                         + (f" ({m.baseline_unavailable_reason or m.baseline_task})" if (m.baseline_unavailable_reason or m.baseline_task) else "")})
            if target_status(m) != "approved":
                issues.append({"kind": "provisional_target", "ref": f"initiative {i.id}",
                               "detail": f"{m.name}: target {m.planned:g} {m.unit} is {target_status(m)} (not approved)"})
            for ms in m.measurements:
                if ms.verification == Verification.unverified and (t - ms.on).days > VERIFY_OVERDUE_DAYS:
                    issues.append({"kind": "overdue_verification", "ref": f"initiative {i.id}",
                                   "detail": f"{m.name} ({ms.period}): waiting {(t - ms.on).days} days for verification"})
        for ml in i.milestones:
            if ml.status != MilestoneStatus.done and ml.due_date and ml.due_date < t:
                issues.append({"kind": "overdue_milestone", "ref": f"initiative {i.id}",
                               "detail": f"{ml.title}: due {ml.due_date.isoformat()}"})
    counts = Counter(x["kind"] for x in issues)
    return {"as_of": t.isoformat(), "issues": issues, "counts": dict(counts),
            "thresholds": {"overdue_verification_days": VERIFY_OVERDUE_DAYS,
                           "status": "provisional (not yet approved by the company)"}}


@router.get("/dashboard")
def dashboard(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Portfolio dashboard (PRD FR-19, section 7): permitted data only, verified and unverified kept apart."""
    t = today()
    hidden = hidden_idea_ids(session, user)
    inits = [i for i in session.exec(select(Initiative).order_by(Initiative.id)).all() if _visible(session, user, i, hidden)]
    views = [initiative_view(i, t) for i in inits]
    ideas_all = [x for x in session.exec(select(Idea)).all() if x.id not in hidden]
    pipeline = Counter(x.status for x in ideas_all)

    decisions = [d for d in session.exec(select(Decision).order_by(Decision.id)).all() if d.idea_id not in hidden]
    first: dict[str, Decision] = {}
    for d in decisions:
        if d.outcome in (Status.APPROVED, Status.REJECTED, Status.PARKED):
            first.setdefault(d.idea_id, d)
    created = {x.id: x.created_at for x in ideas_all}
    days = []
    for iid, d in first.items():
        if iid in created:
            a, b = created[iid], d.created_at
            a, b = a.replace(tzinfo=None), b.replace(tzinfo=None)
            days.append((b - a).total_seconds() / 86400)
    approved = sum(1 for d in first.values() if d.outcome == Status.APPROVED)
    rejected = sum(1 for d in first.values() if d.outcome == Status.REJECTED)
    cohort = [x for x in ideas_all if x.status in Status.POST_APPROVAL]
    tracked = _tracked_ids(session)
    impl = [x for x in cohort if x.status in (Status.IMPLEMENTED, Status.IMPACT_VERIFIED, Status.CLOSED)]
    status_of = {x.id: x.status for x in ideas_all}
    pending_reviews = sum(1 for a in session.exec(select(ReviewAssignment).where(ReviewAssignment.status != "submitted")).all()
                          if status_of.get(a.idea_id) == Status.UNDER_REVIEW)

    verified, unverified = defaultdict(float), defaultdict(float)
    for i in inits:
        for m in i.metrics:
            v, cur = latest(m, verified_only=True), latest(m)
            if v is not None and improvement(m, v.value) is not None:
                verified[(m.name, m.unit, v.period)] += improvement(m, v.value)
            if cur is not None and cur.verification == Verification.unverified and improvement(m, cur.value) is not None:
                unverified[(m.name, m.unit, cur.period)] += improvement(m, cur.value)
    group = lambda d: [{"metric": k[0], "unit": k[1], "period": k[2], "improvement": round(v, 2)}  # noqa: E731
                       for k, v in sorted(d.items())]
    impact_summary = _impact_summary(inits)
    health = Counter(v["health"] for v in views)
    from app.models import Tenant
    tenant = session.get(Tenant, user.tenant_id)
    owned = sum(1 for x in cohort if x.id in tracked)
    return {
        "as_of": t.isoformat(),
        "simulation_label": SIMULATION_LABEL if tenant and tenant.is_demo else None,
        "meta": {"tenant": tenant.name if tenant else None, "generated_at": utcnow().isoformat(),
                 "data": "simulated" if tenant and tenant.is_demo else "live",
                 "scope": "Ideas you are permitted to see; restricted ideas are left out of every count."},
        "kpi_basis": {
            "pipeline": "Distinct permitted ideas by current status (a snapshot, not volume over time; revisions are not new ideas).",
            "decision_turnaround": f"Median days from submission to the first approve, reject or park decision; "
                                   f"{len(days)} decided ideas (pending and revised ideas are not counted as decided).",
            "approval_rate": f"Cohort: ideas with a first decision so far. {approved} approved / "
                             f"({approved} approved + {rejected} rejected); parked shown separately.",
            "implementation_rate": f"Cohort: approved ideas so far. {len(impl)} implemented, verified or closed / "
                                   f"{len(cohort)} approved (work in progress stays in the denominator).",
            "owner_coverage": f"{owned} with an owner / {len(cohort)} approved ideas.",
            "verified_impact": "Sum of verified improvements per metric, unit and period. Unlike units are never added; "
                               "unverified values are shown separately.",
        },
        "pipeline": {s: pipeline.get(s, 0) for s in Status.ALL},
        "kpis": {
            "ideas": len(ideas_all),
            "pending_reviews": pending_reviews,
            "decision_turnaround_days_median": round(statistics.median(days), 1) if days else None,
            "decisions_count": len(days),
            "approval_rate_pct": round(approved / (approved + rejected) * 100, 1) if approved + rejected else None,
            "parked": sum(1 for d in first.values() if d.outcome == Status.PARKED),
            "implementation_rate_pct": round(len(impl) / len(cohort) * 100, 1) if cohort else None,
            "owner_coverage_pct": round(sum(1 for x in cohort if x.id in tracked) / len(cohort) * 100, 1) if cohort else None,
            "approved_without_owner": [x.id for x in cohort if x.id not in tracked],
        },
        "verified_impact": group(verified),
        "unverified_impact": group(unverified),
        "totals": {
            "initiatives": len(views),
            "ideas_in_delivery": sum(len(v["source_idea_ids"]) for v in views),
            "health": {h.value: health.get(h.value, 0) for h in Health},
            "milestones_done": sum(v["milestones_summary"]["done"] for v in views),
            "milestones_total": sum(v["milestones_summary"]["total"] for v in views),
            "milestones_overdue": sum(v["milestones_summary"]["overdue"] for v in views),
            "awaiting_verification": sum(v["awaiting_verification"] for v in views),
            "roi_scenario_planned_annual": round(sum((v["roi_scenario_planned"] or {}).get("annual_benefit", 0)
                                                     for v in views), 2),
        },
        "impact_summary": impact_summary,
        "initiatives": views,
    }


def _impact_summary(inits: list[Initiative]) -> dict:
    """Company-wide outcomes, kept apart by category. Values are summed only within the same metric name, unit and
    period (so the calculation basis matches); hours are never turned into money; no cross-initiative percentage."""
    reached = {s: 0 for s in ACHIEVEMENT_ORDER}
    by_cat: dict[str, dict] = {c: {"label": lbl, "verified": defaultdict(float), "initiatives": set(), "outcomes": []}
                               for c, lbl in OUTCOME_CATEGORIES.items()}
    awaiting = evidence_requested = 0
    with_verified = set()
    for i in inits:
        if i.achievement_stage in ACHIEVEMENT_ORDER:
            for s in ACHIEVEMENT_ORDER[:ACHIEVEMENT_ORDER.index(i.achievement_stage) + 1]:
                reached[s] += 1
        for m in i.metrics:
            cat = by_cat.get(m.outcome_category) or by_cat["operational"]
            v = latest(m, verified_only=True)
            for x in m.measurements:
                awaiting += x.verification == Verification.unverified
                evidence_requested += x.verification == Verification.needs_evidence
            if v is None:
                continue
            with_verified.add(i.id)
            cat["initiatives"].add(i.id)
            imp = improvement(m, v.value)
            # Improvements on the same metric/unit/period add up; a bare result (no usable baseline) is never summed.
            key = (m.name, m.unit, v.period, "improvement", 0) if imp is not None else (m.name, m.unit, v.period, "result", i.id)
            cat["verified"][key] += imp if imp is not None else v.value
        for o in i.outcomes:
            awaiting += o.status == "unverified"
            evidence_requested += o.status == "needs_evidence"
            if o.status == "verified":
                c = by_cat.get(o.category) or by_cat["technical"]
                c["initiatives"].add(i.id)
                c["outcomes"].append({"initiative_id": i.id, "title": o.title,
                                      "stage": ACHIEVEMENT_STAGES.get(o.achievement_stage or "")})
    return {
        "basis": "Verified results only, grouped by category, then by metric, unit and period. Unlike units and "
                 "different calculation bases are never added together; hours are not converted into money.",
        "initiatives": len(inits),
        "achievement_reached": [{"stage": s, "label": ACHIEVEMENT_STAGES[s], "initiatives": reached[s]} for s in ACHIEVEMENT_ORDER],
        "no_stage_confirmed": sum(1 for i in inits if i.achievement_stage not in ACHIEVEMENT_ORDER),
        "initiatives_with_verified_results": len(with_verified),
        "awaiting_verification": awaiting,
        "evidence_requested": evidence_requested,
        "categories": [
            {"category": c, "label": d["label"], "initiatives": len(d["initiatives"]),
             "verified": [{"metric": k[0], "unit": k[1], "period": k[2], "basis": k[3], "value": round(val, 2),
                           "initiative_id": k[4] or None}
                          for k, val in sorted(d["verified"].items())],
             "outcomes": d["outcomes"]}
            for c, d in by_cat.items()
        ],
    }
