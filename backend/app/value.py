"""Value to the company: the core question of every idea (product decision, 10 Dec 2026).

Three layers are always kept apart and never added together:
- expected value: what the employee claims and what the AI reads from it (potential, never verified);
- measured value: results reported by the employee or the delivery owner (unverified until checked);
- verified value: delivery measurements an authorised person verified.
Hours are never converted into money here, and incompatible metrics are never summed into one total.
"""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from .config import STAGE_LABELS
from .evaluation.schema import VALUE_TYPE_LABELS
from .models import Evaluation, Idea

REALISATION_LABELS = {"potential": "Potential value (not built yet)",
                      "partly_realised": "Partly shown (POC or pilot, as claimed)",
                      "realised_claimed": "In use (value claimed, not yet verified)"}


def _delivery(session: Session, idea_id: str) -> tuple[list[dict], list[dict]]:
    """Measured and verified results from the delivery module, per metric (never summed across metrics)."""
    try:
        from delivery.impact import latest
        from delivery.models import ImpactMetric, Initiative
    except ModuleNotFoundError:
        return [], []
    measured, verified = [], []
    for ini in session.exec(select(Initiative).where(Initiative.source_idea_ids.contains(idea_id))).all():
        if idea_id not in (ini.source_idea_ids or "").split(","):
            continue
        for m in session.exec(select(ImpactMetric).where(ImpactMetric.initiative_id == ini.id)).all():
            base = {"metric": m.name, "unit": m.unit, "baseline": m.baseline, "target": m.planned,
                    "kind": getattr(m.kind, "value", m.kind), "initiative_id": ini.id}
            last = latest(m)
            if last is not None:
                measured.append({**base, "value": last.value, "period": last.period, "on": str(last.on),
                                 "reported_by": last.reported_by})
            lv = latest(m, verified_only=True)
            if lv is not None:
                verified.append({**base, "value": lv.value, "period": lv.period, "on": str(lv.on),
                                 "verified_by": lv.verified_by})
    return measured, verified


def value_view(session: Session, idea: Idea, ev: Optional[Evaluation]) -> dict:
    rep = (ev.report or {}) if ev and ev.status == "done" else {}
    va = rep.get("value_assessment") or {}
    details = idea.details or {}
    measured, verified = _delivery(session, idea.id)
    claimed = [{"label": "Expected impact", "text": idea.expected_impact}] if idea.expected_impact else []
    for k, label in (("measured_results", "Results the employee measured"), ("adoption", "Users and adoption"),
                     ("test_results", "Test results")):
        if details.get(k):
            claimed.append({"label": label, "text": details[k]})
    stage = idea.maturity_stage
    realisation = va.get("realisation")
    label = REALISATION_LABELS.get(realisation or "")
    # Delivery facts outrank the AI's submission-time reading of the stage.
    if verified:
        realisation, label = "verified", "Value verified in delivery"
    elif measured:
        realisation, label = "measured", "Being measured in delivery (not yet verified)"
    return {
        "summary": va.get("summary"),
        "items": [{**i, "label": VALUE_TYPE_LABELS.get(i.get("type"), i.get("type"))} for i in va.get("items") or []],
        "scale": va.get("scale"),
        "realisation": realisation,
        "realisation_label": label,
        # The submission-time checklist of missing proof is moot once a person verified a result.
        "evidence_needed": [] if verified else (va.get("evidence_needed") or []),
        "confidence": va.get("confidence"),
        "assessed": bool(va),
        "evaluation_id": ev.id if ev else None,
        "stage": stage, "stage_label": STAGE_LABELS.get(stage or 0),
        "claimed": claimed,
        "measured": measured,
        "verified": verified,
    }
