"""Pure calculations for planned vs actual impact (PRD section 7).

  decrease metric: improvement = baseline - actual;  increase: improvement = actual - baseline
  target attainment = realised improvement / planned improvement (positive denominator, same unit/period)
Overachievement is not capped and negative outcomes are shown. Only VERIFIED actuals enter
verified totals. Hours are capacity released, not cash: the ROI block below is a clearly
labelled scenario from the context document and is never added to verified results.
"""
from datetime import date
from typing import Optional

from .models import (
    ACHIEVEMENT_STAGES, BASELINE_STATUSES, OUTCOME_CATEGORIES, TARGET_STATUSES, Direction, Health, ImpactMetric,
    Initiative, InitiativeOutcome, Measurement, MilestoneStatus, Verification,
)


# Results that no longer count as the current reported value (a corrected or replacement value follows).
SUPERSEDED = {Verification.returned, Verification.rejected}


def baseline_status(metric: ImpactMetric) -> str:
    """Explicit status, or derived for rows created before statuses existed. Never assumes zero."""
    if metric.baseline_status:
        return metric.baseline_status
    if metric.baseline is not None:
        return "established"
    if (metric.baseline_unavailable_reason or "").strip():
        return "unavailable"
    return "not_established"


def usable_baseline(metric: ImpactMetric) -> Optional[float]:
    """The baseline only counts once it is established (a measured value or a genuine new-metric zero)."""
    return metric.baseline if baseline_status(metric) in ("established", "new_zero") else None


def target_status(metric: ImpactMetric) -> str:
    if metric.target_status:
        return metric.target_status
    return "approved" if metric.target_approved_by else "proposed"


def improvement(metric: ImpactMetric, value: Optional[float]) -> Optional[float]:
    base = usable_baseline(metric)
    if value is None or base is None or metric.direction == Direction.target:
        return None
    return round(value - base if metric.direction == Direction.increase else base - value, 4)


def planned_improvement(metric: ImpactMetric) -> Optional[float]:
    return improvement(metric, metric.planned)


def target_met(metric: ImpactMetric, value: Optional[float]) -> Optional[bool]:
    """For 'hit a value or range' metrics: met / not met. No percentage is invented."""
    if value is None or metric.direction != Direction.target:
        return None
    lo = metric.planned
    hi = metric.target_max if metric.target_max is not None else metric.planned
    lo, hi = min(lo, hi), max(lo, hi)
    return lo <= value <= hi


def attainment(metric: ImpactMetric, value: Optional[float]) -> Optional[float]:
    """Share of the planned improvement achieved. Only when baseline and target make it meaningful:
    the planned improvement must be positive in the metric's direction (so a zero baseline is safe and
    there is never a division by zero). Overachievement is not capped; negative outcomes are shown."""
    real, plan = improvement(metric, value), planned_improvement(metric)
    if real is None or not plan or plan <= 0:
        return None
    return round(real / plan * 100, 1)


def attainment_basis(metric: ImpactMetric) -> str:
    """How progress is calculated for this metric, shown when a user inspects it."""
    if metric.direction == Direction.target:
        rng = (f"{metric.planned:g} to {metric.target_max:g}" if metric.target_max is not None
               else f"{metric.planned:g}")
        return f"Target is a specific value ({rng} {metric.unit}): shown as met or not met, no percentage."
    word = "higher" if metric.direction == Direction.increase else "lower"
    formula = ("(result - baseline) / (target - baseline)" if metric.direction == Direction.increase
               else "(baseline - result) / (baseline - target)")
    return f"{word.capitalize()} is better. Attainment = {formula} x 100, using the same unit and comparable periods."


def attainment_note(metric: ImpactMetric, value: Optional[float]) -> Optional[str]:
    """Why attainment cannot be calculated (spec 7.2: say why instead of inventing a percentage)."""
    bs = baseline_status(metric)
    if bs == "measuring":
        return "Not calculable yet: the baseline is still being measured"
    if bs == "not_established":
        return "Not calculable: baseline not established"
    if bs == "unavailable":
        return ("Not calculable: no baseline, so an improvement cannot be verified"
                + (f" ({metric.baseline_unavailable_reason})" if metric.baseline_unavailable_reason else ""))
    if metric.direction == Direction.target:
        return None if value is not None else "No result reported yet"
    plan = planned_improvement(metric)
    if plan is None or plan <= 0:
        return "Not calculable: the target is not an improvement on the baseline"
    if value is None:
        return "No result reported yet"
    return None


def latest(metric: ImpactMetric, verified_only: bool = False) -> Optional[Measurement]:
    ms = [m for m in metric.measurements if m.verification not in SUPERSEDED
          and (not verified_only or m.verification == Verification.verified)]
    return max(ms, key=lambda m: (m.on, m.id or 0)) if ms else None


def latest_value(metric: ImpactMetric) -> Optional[float]:
    m = latest(metric)
    return m.value if m else None


def realisation_pct(metric: ImpactMetric) -> Optional[float]:
    return attainment(metric, latest_value(metric))


def roi_scenario(initiative: Initiative, hours_per_week: Optional[float]) -> Optional[dict]:
    """Context-document formula, kept only as a labelled scenario (PRD: do not monetise hours)."""
    if hours_per_week is None or initiative.cost_per_hour <= 0:
        return None
    benefit = hours_per_week * initiative.working_weeks * initiative.cost_per_hour
    spend = initiative.initial_cost + initiative.annual_maintenance
    net = benefit - spend
    monthly = (benefit - initiative.annual_maintenance) / 12
    return {
        "label": "Scenario only: hours x assumed cost per hour. Not a verified financial benefit.",
        "annual_benefit": round(benefit, 2),
        "net_first_year": round(net, 2),
        "roi_pct": round(net / spend * 100, 1) if spend else None,
        "payback_months": round(initiative.initial_cost / monthly, 1) if monthly > 0 else None,
    }


def roi_metric(initiative: Initiative) -> Optional[ImpactMetric]:
    return next((m for m in initiative.metrics if m.drives_roi), None)


def milestone_summary(initiative: Initiative, today: date) -> dict:
    ms = initiative.milestones
    done = sum(1 for m in ms if m.status == MilestoneStatus.done)
    overdue = [m for m in ms if m.status != MilestoneStatus.done and m.due_date < today]
    upcoming = sorted((m for m in ms if m.status != MilestoneStatus.done), key=lambda m: m.due_date)
    return {
        "total": len(ms), "done": done, "overdue": len(overdue),
        "progress_pct": round(done / len(ms) * 100) if ms else 0,
        "next": {"title": upcoming[0].title, "due_date": upcoming[0].due_date.isoformat()} if upcoming else None,
    }


def suggested_health(initiative: Initiative, today: date) -> Health:
    """Rule-based hint shown next to the owner's reported health (never overrides it)."""
    s = milestone_summary(initiative, today)
    if s["total"] and s["done"] == s["total"]:
        return Health.completed
    if s["overdue"] >= 2:
        return Health.blocked
    if s["overdue"] == 1:
        return Health.at_risk
    if s["done"] == 0 and not any(m.status == MilestoneStatus.in_progress for m in initiative.milestones):
        return Health.not_started
    return Health.on_track


VERIFICATION_LABELS = {
    "unverified": "Awaiting verification", "verified": "Verified result", "returned": "Returned for correction",
    "rejected": "Rejected by verifier", "needs_evidence": "Evidence requested",
}


def measurement_view(m: Measurement) -> dict:
    return {"id": m.id, "on": m.on.isoformat(), "value": m.value, "period": m.period, "evidence_ref": m.evidence_ref,
            "note": m.note, "reported_by": m.reported_by, "reported_by_id": m.reported_by_id,
            "verification": m.verification, "verification_label": VERIFICATION_LABELS.get(getattr(m.verification, "value", m.verification)),
            "verified_by": m.verified_by,
            "verified_at": m.verified_at.isoformat() if m.verified_at else None,
            "verification_note": m.verification_note}


def _enum(v):
    return getattr(v, "value", v)


def metric_view(metric: ImpactMetric) -> dict:
    cur, ver = latest(metric), latest(metric, verified_only=True)
    bs, ts = baseline_status(metric), target_status(metric)
    return {
        "id": metric.id, "name": metric.name, "unit": metric.unit, "kind": metric.kind,
        "direction": metric.direction, "baseline": metric.baseline, "baseline_period": metric.baseline_period,
        "baseline_unavailable_reason": metric.baseline_unavailable_reason,
        "baseline_status": bs, "baseline_status_label": BASELINE_STATUSES.get(bs, bs),
        "baseline_task": metric.baseline_task, "baseline_task_due": metric.baseline_task_due.isoformat() if metric.baseline_task_due else None,
        "baseline_note": metric.baseline_note,
        "planned": metric.planned, "target_max": metric.target_max, "target_period": metric.target_period,
        "target_date": metric.target_date.isoformat() if metric.target_date else None,
        "contributor_estimate": metric.contributor_estimate, "ai_projection": metric.ai_projection,
        "planned_source": metric.planned_source, "evidence_ref": metric.evidence_ref,
        "assumptions": metric.assumptions, "recurring": metric.recurring,
        "measurement_owner": metric.measurement_owner, "drives_roi": metric.drives_roi,
        "outcome_category": metric.outcome_category,
        "outcome_category_label": OUTCOME_CATEGORIES.get(metric.outcome_category, metric.outcome_category),
        "expected_outcome": metric.expected_outcome, "measurement_method": metric.measurement_method,
        "evidence_required": metric.evidence_required, "verifier_id": metric.verifier_id, "verifier": metric.verifier,
        "is_primary": metric.is_primary,
        "planned_improvement": planned_improvement(metric),
        "actual": cur.value if cur else None,
        "actual_period": cur.period if cur else None,
        "actual_verification": cur.verification if cur else None,
        "realisation_pct": attainment(metric, cur.value if cur else None),
        "attainment_note": attainment_note(metric, cur.value if cur else None),
        "attainment_basis": attainment_basis(metric),
        "target_met": target_met(metric, cur.value if cur else None),
        "target_status": ts, "target_status_label": TARGET_STATUSES.get(ts, ts),
        "target_approved_by": metric.target_approved_by, "target_review_note": metric.target_review_note,
        "verified_actual": ver.value if ver else None,
        "verified_period": ver.period if ver else None,
        "verified_by": ver.verified_by if ver else None,
        "verified_improvement": improvement(metric, ver.value) if ver else None,
        "verified_attainment_pct": attainment(metric, ver.value) if ver else None,
        "verified_target_met": target_met(metric, ver.value) if ver else None,
        "verification_status": _result_status(metric),
        "measurements": [measurement_view(m) for m in sorted(metric.measurements, key=lambda m: (m.on, m.id or 0))],
    }


def _result_status(metric: ImpactMetric) -> str:
    """One word for the list: no_result | awaiting | needs_evidence | verified | returned | rejected."""
    if not metric.measurements:
        return "no_result"
    newest = max(metric.measurements, key=lambda m: m.id or 0)  # most recent submission
    v = _enum(newest.verification)
    return "awaiting" if v == "unverified" else v


def primary_metric(i: Initiative) -> Optional[ImpactMetric]:
    return next((m for m in i.metrics if m.is_primary), None) or (min(i.metrics, key=lambda m: m.id or 0) if i.metrics else None)


def outcome_view(o: InitiativeOutcome) -> dict:
    return {"id": o.id, "category": o.category, "category_label": OUTCOME_CATEGORIES.get(o.category, o.category),
            "title": o.title, "description": o.description, "evidence_ref": o.evidence_ref,
            "achievement_stage": o.achievement_stage,
            "achievement_stage_label": ACHIEVEMENT_STAGES.get(o.achievement_stage or "") if o.achievement_stage else None,
            "on": o.on.isoformat(), "status": o.status, "status_label": VERIFICATION_LABELS.get(o.status, o.status),
            "evidence_missing": not (o.evidence_ref or "").strip(),
            "reported_by": o.reported_by, "reported_by_id": o.reported_by_id, "verified_by": o.verified_by,
            "verified_at": o.verified_at.isoformat() if o.verified_at else None, "verification_note": o.verification_note}


def initiative_view(i: Initiative, today: date, detail: bool = False) -> dict:
    rm = roi_metric(i)
    planned_hours = planned_improvement(rm) if rm else None
    ver = latest(rm, verified_only=True) if rm else None
    metrics = [metric_view(m) for m in i.metrics]
    pm = primary_metric(i)
    pmv = next((m for m in metrics if pm and m["id"] == pm.id), None)
    pending = lambda v: _enum(v) == "unverified"  # noqa: E731
    view = {
        "id": i.id, "title": i.title, "summary": i.summary,
        "business_objective": i.business_objective, "expected_outcome": i.expected_outcome,
        "source_idea_ids": [s for s in i.source_idea_ids.split(",") if s],
        "owner": i.owner, "owner_id": i.owner_id, "contributors": i.contributors, "resource_note": i.resource_note,
        "sponsor": i.sponsor, "assigned_by": i.assigned_by, "stage": i.stage, "completion_note": i.completion_note,
        "achievement_stage": i.achievement_stage,
        "achievement_stage_label": ACHIEVEMENT_STAGES.get(i.achievement_stage) if i.achievement_stage else None,
        "start_date": i.start_date.isoformat() if i.start_date else None,
        "target_date": i.target_date.isoformat() if i.target_date else None,
        "health": i.health, "suggested_health": suggested_health(i, today),
        "milestones_summary": milestone_summary(i, today),
        # Kept for API compatibility. It used to average percentages of unlike metrics; it is now the PRIMARY
        # metric's verified attainment only (spec 11: no averaging across different metrics).
        "avg_verified_attainment_pct": pmv["verified_attainment_pct"] if pmv else None,
        "primary_metric": pmv and {k: pmv[k] for k in (
            "id", "name", "unit", "direction", "outcome_category", "outcome_category_label", "baseline", "baseline_status",
            "baseline_status_label", "planned", "target_max", "target_status", "target_status_label", "actual", "actual_period",
            "actual_verification", "verified_actual", "verified_period", "verified_attainment_pct", "verified_target_met",
            "verification_status", "attainment_note", "attainment_basis")},
        "awaiting_verification": sum(1 for m in i.metrics for x in m.measurements if pending(x.verification))
                                 + sum(1 for o in i.outcomes if pending(o.status)),
        "evidence_requested": sum(1 for m in i.metrics for x in m.measurements if _enum(x.verification) == "needs_evidence")
                              + sum(1 for o in i.outcomes if o.status == "needs_evidence"),
        "outcomes_summary": {
            "total": len(i.outcomes), "verified": sum(1 for o in i.outcomes if o.status == "verified"),
            "categories": sorted({o.category for o in i.outcomes}),
        },
        "roi_scenario_planned": roi_scenario(i, planned_hours),
        "roi_scenario_verified": roi_scenario(i, improvement(rm, ver.value)) if ver else None,
        "metrics": metrics,
        "last_update": None,
    }
    if i.updates:
        u = max(i.updates, key=lambda u: (u.on, u.id or 0))
        view["last_update"] = {"on": u.on.isoformat(), "author": u.author, "health": u.health, "note": u.note}
    if detail:
        view["assumptions"] = {"cost_per_hour": i.cost_per_hour, "initial_cost": i.initial_cost,
                               "annual_maintenance": i.annual_maintenance, "working_weeks": i.working_weeks}
        view["milestones"] = [
            {"id": m.id, "title": m.title, "owner": m.owner, "due_date": m.due_date.isoformat(),
             "status": m.status, "completed_on": m.completed_on.isoformat() if m.completed_on else None,
             "overdue": m.status != MilestoneStatus.done and m.due_date < today}
            for m in sorted(i.milestones, key=lambda m: m.due_date)
        ]
        view["updates"] = [
            {"id": u.id, "on": u.on.isoformat(), "author": u.author, "health": u.health, "note": u.note}
            for u in sorted(i.updates, key=lambda u: (u.on, u.id or 0), reverse=True)
        ]
        view["outcomes"] = [outcome_view(o) for o in sorted(i.outcomes, key=lambda o: (o.on, o.id or 0))]
    return view
