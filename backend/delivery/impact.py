"""Pure calculations for planned vs actual impact (PRD section 7).

  decrease metric: improvement = baseline - actual;  increase: improvement = actual - baseline
  target attainment = realised improvement / planned improvement (positive denominator, same unit/period)
Overachievement is not capped and negative outcomes are shown. Only VERIFIED actuals enter
verified totals. Hours are capacity released, not cash: the ROI block below is a clearly
labelled scenario from the context document and is never added to verified results.
"""
from datetime import date
from typing import Optional

from .models import Direction, Health, ImpactMetric, Initiative, Measurement, MilestoneStatus, Verification


def improvement(metric: ImpactMetric, value: Optional[float]) -> Optional[float]:
    if value is None or metric.baseline is None:
        return None
    return round(value - metric.baseline if metric.direction == Direction.increase else metric.baseline - value, 4)


def planned_improvement(metric: ImpactMetric) -> Optional[float]:
    return improvement(metric, metric.planned)


def attainment(metric: ImpactMetric, value: Optional[float]) -> Optional[float]:
    real, plan = improvement(metric, value), planned_improvement(metric)
    if real is None or not plan or plan <= 0:
        return None
    return round(real / plan * 100, 1)


def attainment_note(metric: ImpactMetric, value: Optional[float]) -> Optional[str]:
    """Why attainment cannot be calculated (spec 7.2: say why instead of inventing a percentage)."""
    if metric.baseline is None:
        return "Not calculable: no baseline" + (f" ({metric.baseline_unavailable_reason})"
                                                 if metric.baseline_unavailable_reason else "")
    plan = planned_improvement(metric)
    if plan is None or plan <= 0:
        return "Not calculable: the target is not an improvement on the baseline"
    if value is None:
        return "No actual reported yet"
    return None


def latest(metric: ImpactMetric, verified_only: bool = False) -> Optional[Measurement]:
    ms = [m for m in metric.measurements if m.verification != Verification.returned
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


def measurement_view(m: Measurement) -> dict:
    return {"id": m.id, "on": m.on.isoformat(), "value": m.value, "period": m.period, "evidence_ref": m.evidence_ref,
            "note": m.note, "reported_by": m.reported_by, "reported_by_id": m.reported_by_id,
            "verification": m.verification, "verified_by": m.verified_by,
            "verified_at": m.verified_at.isoformat() if m.verified_at else None,
            "verification_note": m.verification_note}


def metric_view(metric: ImpactMetric) -> dict:
    cur, ver = latest(metric), latest(metric, verified_only=True)
    return {
        "id": metric.id, "name": metric.name, "unit": metric.unit, "kind": metric.kind,
        "direction": metric.direction, "baseline": metric.baseline, "baseline_period": metric.baseline_period,
        "baseline_unavailable_reason": metric.baseline_unavailable_reason,
        "planned": metric.planned, "target_period": metric.target_period,
        "contributor_estimate": metric.contributor_estimate, "ai_projection": metric.ai_projection,
        "planned_source": metric.planned_source, "evidence_ref": metric.evidence_ref,
        "assumptions": metric.assumptions, "recurring": metric.recurring,
        "measurement_owner": metric.measurement_owner, "drives_roi": metric.drives_roi,
        "planned_improvement": planned_improvement(metric),
        "actual": cur.value if cur else None,
        "actual_verification": cur.verification if cur else None,
        "realisation_pct": attainment(metric, cur.value if cur else None),
        "attainment_note": attainment_note(metric, cur.value if cur else None),
        "target_status": "approved" if metric.target_approved_by else "provisional",
        "target_approved_by": metric.target_approved_by,
        "verified_actual": ver.value if ver else None,
        "verified_improvement": improvement(metric, ver.value) if ver else None,
        "verified_attainment_pct": attainment(metric, ver.value) if ver else None,
        "measurements": [measurement_view(m) for m in sorted(metric.measurements, key=lambda m: (m.on, m.id or 0))],
    }


def initiative_view(i: Initiative, today: date, detail: bool = False) -> dict:
    rm = roi_metric(i)
    planned_hours = planned_improvement(rm) if rm else None
    ver = latest(rm, verified_only=True) if rm else None
    metrics = [metric_view(m) for m in i.metrics]
    pcts = [m["verified_attainment_pct"] for m in metrics if m["verified_attainment_pct"] is not None]
    view = {
        "id": i.id, "title": i.title, "summary": i.summary,
        "source_idea_ids": [s for s in i.source_idea_ids.split(",") if s],
        "owner": i.owner, "owner_id": i.owner_id, "contributors": i.contributors, "resource_note": i.resource_note,
        "sponsor": i.sponsor, "assigned_by": i.assigned_by, "stage": i.stage, "completion_note": i.completion_note,
        "start_date": i.start_date.isoformat() if i.start_date else None,
        "target_date": i.target_date.isoformat() if i.target_date else None,
        "health": i.health, "suggested_health": suggested_health(i, today),
        "milestones_summary": milestone_summary(i, today),
        "avg_verified_attainment_pct": round(sum(pcts) / len(pcts), 1) if pcts else None,
        "awaiting_verification": sum(1 for m in i.metrics for x in m.measurements
                                     if x.verification == Verification.unverified),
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
    return view
