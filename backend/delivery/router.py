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
from .impact import improvement, initiative_view, latest
from .models import (
    CompleteIn, Health, ImpactMetric, ImpactMetricCreate, Initiative, InitiativeCreate, InitiativeUpdate,
    Measurement, MeasurementCreate, Milestone, MilestoneCreate, MilestonePatch, MilestoneStatus,
    StatusUpdate, StatusUpdateCreate, Verification, VerifyIn,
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


def _view(session: Session, actor: Actor, i: Initiative, detail: bool = False) -> dict:
    v = initiative_view(i, today(), detail=detail)
    v["can_edit"] = actor.id == i.owner_id
    v["can_reassign"] = all(ideas.can_assign_owner(session, actor, ideas.load(session, x))[0] for x in _ids(i))
    v["idea_statuses"] = {x: ideas.idea_status(session, x) for x in _ids(i)}
    if detail:
        for m in v["metrics"]:
            for x in m["measurements"]:
                x["can_verify"] = x["verification"] == "unverified" and ideas.can_verify(actor, i.owner_id, x["reported_by_id"])[0]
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
        if m.baseline is None and not (m.baseline_unavailable_reason or "").strip():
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


@router.post("/initiatives/{initiative_id}/metrics", status_code=201)
def add_metric(initiative_id: int, body: ImpactMetricCreate, user: Actor = Depends(current_user),
               session: Session = Depends(get_session)):
    i = _initiative(session, user, initiative_id)
    _require_owner(user, i)
    if body.drives_roi and any(m.drives_roi for m in i.metrics):
        raise HTTPException(409, "This initiative already has an ROI scenario metric")
    if body.baseline is None and not (body.baseline_unavailable_reason or "").strip():
        raise HTTPException(422, "Give a baseline or document why it is unavailable")
    m = ImpactMetric(**body.model_dump(), initiative_id=initiative_id)
    session.add(m)
    session.commit()
    session.refresh(m)
    return m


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
           and m.verification != Verification.returned]
    if dup:
        raise HTTPException(409, f"Duplicate benefit count: '{metric.name}' already has an actual for {body.period}. "
                                 "Revise it by having the verifier return it first.")
    m = Measurement(**body.model_dump(), metric_id=metric_id, reported_by=user.name, reported_by_id=user.id)
    session.add(m)
    ideas.log(session, _ids(i), "verification", user,
              f"Actual reported for '{metric.name}': {body.value:g} {metric.unit} ({body.period}), evidence "
              f"{body.evidence_ref}. Awaiting independent verification.")
    session.commit()
    session.refresh(m)
    return m


@router.post("/measurements/{measurement_id}/verify")
def verify(measurement_id: int, body: VerifyIn, user: Actor = Depends(current_user),
           session: Session = Depends(get_session)):
    """Independent verifier accepts or returns an actual (with reason). Accepting the evidence for an
    Implemented initiative moves its ideas to Impact Verified."""
    m = _get(session, Measurement, measurement_id)
    metric = _get(session, ImpactMetric, m.metric_id)
    i = _initiative(session, user, metric.initiative_id)
    ok, why = ideas.can_verify(user, i.owner_id, m.reported_by_id)
    if not ok:
        raise HTTPException(403, why)
    if m.verification != Verification.unverified:
        raise HTTPException(409, f"Already {m.verification.value}")
    if not body.accept and not body.note.strip():
        raise HTTPException(422, "Give a reason when returning an actual")
    m.verification = Verification.verified if body.accept else Verification.returned
    m.verified_by, m.verified_by_id, m.verified_at, m.verification_note = user.name, user.id, utcnow(), body.note or None
    session.add(m)
    ideas.log(session, _ids(i), "verification", user,
              f"{'Verified' if body.accept else 'Returned'} actual for '{metric.name}' ({m.period}): {m.value:g} "
              f"{metric.unit}." + (f" {body.note}" if body.note else ""))
    if body.accept and i.stage == "implemented":
        ideas.move(session, _ids(i), {Status.IMPLEMENTED}, Status.IMPACT_VERIFIED, user,
                   f"Impact verified by {user.name} (independent of owner {i.owner})")
    session.commit()
    return _view(session, user, i, detail=True)


@router.post("/metrics/{metric_id}/approve-target")
def approve_target(metric_id: int, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Targets stay provisional until a department head or leadership approver (not the owner) approves them."""
    from app.models import Role
    metric = _get(session, ImpactMetric, metric_id)
    i = _initiative(session, user, metric.initiative_id)
    from app.auth import is_line_manager
    if not (user.has(Role.DEP, Role.LDR) or any(is_line_manager(user, ideas.load(session, x)) for x in _ids(i))):
        raise HTTPException(403, "Only the reporting manager, a department head or leadership can approve a target")
    if user.id == i.owner_id:
        raise HTTPException(403, "The implementation owner cannot approve their own target")
    if metric.target_approved_by:
        raise HTTPException(409, "This target is already approved")
    metric.target_approved_by, metric.target_approved_at = user.name, utcnow()
    session.add(metric)
    ideas.log(session, _ids(i), "verification", user,
              f"Target approved for '{metric.name}': {metric.planned:g} {metric.unit} ({metric.target_period or 'period not set'}).")
    session.commit()
    return _view(session, user, i, detail=True)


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
            if m.baseline is None:
                issues.append({"kind": "missing_baseline", "ref": f"initiative {i.id}",
                               "detail": f"{m.name}: no baseline ({m.baseline_unavailable_reason or 'no reason given'})"})
            if not m.target_approved_by:
                issues.append({"kind": "provisional_target", "ref": f"initiative {i.id}",
                               "detail": f"{m.name}: target {m.planned:g} {m.unit} is provisional (not approved)"})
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
        "initiatives": views,
    }
