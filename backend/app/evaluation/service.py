"""Runs an evaluation for an idea revision and stores it with provenance."""
from __future__ import annotations

import logging
import re
from typing import Optional

from sqlmodel import Session

from ..company import active_profile, as_dict, priorities, reference_pattern
from ..departments import idea_departments
from ..rubric import active_rubric, find_version
from ..secrets_store import company_credentials
from ..config import AI_ACTOR, AI_FALLBACK_TO_OFFLINE, CRITERIA, DEPARTMENTS, IDEA_TYPE_KEYS, PROMPT_VERSION, RUBRIC_VERSION
from ..models import Evaluation, HistoryEvent, Idea, utcnow
from ..tenancy import bind_tenant
from .providers import PROVIDERS, resolve
from .schema import AIReport, CriterionRating

log = logging.getLogger(__name__)
WEIGHTS = {c["key"]: c["weight"] for c in CRITERIA}
IDEA_FIELDS = ("title", "department", "description", "expected_impact", "problem", "solution",
               "affected_people", "evidence", "target_customer", "market_opportunity", "revenue_model")


def compute_score(report: AIReport, criteria: Optional[list[dict]] = None) -> Optional[float]:
    """sum(weight x rating / 5) over the rubric's criteria, one decimal. None ("Incomplete assessment")
    if any criterion is Unknown. Never taken from the model. `criteria` = the company's rubric version."""
    w = {c["key"]: float(c["weight"]) for c in criteria} if criteria else WEIGHTS
    by_key = {c.key: c.rating for c in report.criteria}
    missing = set(w) - set(by_key)
    if missing:
        raise ValueError(f"Assessment is missing criteria: {sorted(missing)}")
    if any(by_key[k] is None for k in w):
        return None
    return round(sum(w[k] * by_key[k] / 5 for k in w), 1)


# Backwards-compatible name used by older modules.
weighted_score = compute_score


def sanitise(report: AIReport, idea_id: str, profile: Optional[dict] = None) -> AIReport:
    """Keep only resolvable references, allowed departments and the profile's priorities."""
    profile = profile or as_dict(None)
    ids = {p["id"] for p in priorities(profile)}
    ok = re.compile(rf"^({re.escape(idea_id)}\.({'|'.join(IDEA_FIELDS)})|{reference_pattern(profile)})$")
    for c in report.criteria:
        c.references = [r for r in dict.fromkeys(c.references)
                        if ok.match(r) and (".priority-" not in r or r.split(".")[-1] in ids)]
    report.strategic_priorities = [p for p in report.strategic_priorities if p.priority_id in ids]
    rubric = profile.get("rubric") if profile else None
    if rubric:  # keep the company's criteria only, in its order; one this evaluator did not rate is Unknown
        got = {c.key: c for c in report.criteria}
        report.criteria = [got.get(c["key"]) or CriterionRating(
            key=c["key"], rating=None, rationale="Not assessed by this evaluator (a live AI model can rate custom criteria).",
            references=[], confidence="low") for c in rubric]
    report.suggested_departments = [d for d in report.suggested_departments if d.department in (profile.get("departments") or DEPARTMENTS)]
    return report


def idea_fields(idea: Idea, profile: Optional[dict] = None) -> dict:
    """What the evaluator sees. `_profile` is trusted configuration (goes into the system prompt);
    every other key is the untrusted submission."""
    d = {"id": idea.id, "revision": idea.revision, "title": idea.title, "department": idea.department,
         "description": idea.description, "expected_impact": idea.expected_impact}
    if idea.idea_type in IDEA_TYPE_KEYS:
        d["idea_type"] = idea.idea_type
    if profile:
        d["_profile"] = profile
    for k, v in (idea.details or {}).items():
        if k in IDEA_FIELDS and v:
            d[k] = v
    return d


def create_pending(session: Session, idea: Idea, provider: Optional[str]) -> Evaluation:
    ev = Evaluation(idea_id=idea.id, revision=idea.revision, requested_provider=provider or "auto",
                    rubric_version=active_rubric(session)["version"], prompt_version=PROMPT_VERSION)
    session.add(ev)
    session.commit()
    session.refresh(ev)
    return ev


def store_report(ev: Evaluation, report: AIReport, profile: Optional[dict] = None) -> None:
    report = sanitise(report, ev.idea_id, profile)
    if profile:
        ev.profile_version = profile.get("version")
    ev.report = report.model_dump()
    ev.weighted_score = compute_score(report, profile.get("rubric") if profile else None)
    ev.complete = ev.weighted_score is not None


def score_note(ev: Evaluation) -> str:
    total = f"{ev.weighted_score}/100" if ev.complete else "Incomplete assessment (some criteria Unknown)"
    prof = f", company profile v{ev.profile_version}" if ev.profile_version else ""
    return f"{total} by {ev.provider} ({ev.model}), {ev.rubric_version}, {ev.prompt_version}{prof}"


def run_evaluation(engine, evaluation_id: int, provider: Optional[str] = None, model: Optional[str] = None) -> None:
    """Background job. Uses its own session. A failure never loses the idea; it can be retried."""
    with Session(engine) as session:
        ev = session.get(Evaluation, evaluation_id)
        bind_tenant(session, ev.tenant_id)  # the job works only inside the idea's tenant
        idea = session.get(Idea, ev.idea_id)
        profile = as_dict(active_profile(session))
        profile["departments"] = idea_departments(session)
        rv = find_version(session, ev.rubric_version) or active_rubric(session)
        profile["rubric"] = rv["criteria"]
        fields = idea_fields(idea, profile)
        note = None
        with company_credentials(session):
            try:
                p = resolve(provider or ev.requested_provider)
                used_model = p.model(model)
                try:
                    report = p.evaluate(fields, model)
                except Exception as exc:  # provider failure
                    if not AI_FALLBACK_TO_OFFLINE or p.name == "offline":
                        raise
                    log.warning("Provider %s failed, using offline rubric: %s", p.name, exc)
                    note = f"{p.label} failed ({type(exc).__name__}: {str(exc)[:200]}); offline rubric used instead."
                    p = PROVIDERS["offline"]
                    used_model = p.model()
                    report = p.evaluate(fields)
                store_report(ev, report, profile)
                ev.provider, ev.model, ev.status, ev.error = (p.label if p.custom else p.name), used_model, "done", note
            except Exception as exc:
                log.exception("Evaluation %s failed", evaluation_id)
                ev.status, ev.error = "failed", f"{type(exc).__name__}: {str(exc)[:500]}"
        ev.completed_at = utcnow()
        session.add(ev)
        session.add(HistoryEvent(
            idea_id=idea.id, revision=ev.revision, kind="evaluated", actor=AI_ACTOR,
            note=(score_note(ev) if ev.status == "done"
                  else f"AI unavailable: {ev.error}. The idea is saved; retry or continue with manual review."),
        ))
        session.commit()


def sweep_stale_pending(session: Session, minutes: int) -> int:
    """Background jobs run in-process, so a restart can leave evaluations 'pending' forever.
    On startup, mark old pending ones failed (with a history note) so users can retry them."""
    from datetime import timedelta
    from sqlmodel import select
    cutoff = utcnow() - timedelta(minutes=minutes)
    stale = [ev for ev in session.exec(select(Evaluation).where(Evaluation.status == "pending")).all()
             if ev.created_at and ev.created_at.replace(tzinfo=None) < cutoff.replace(tzinfo=None)]
    for ev in stale:
        ev.status, ev.error, ev.completed_at = "failed", "Interrupted (server restarted before the AI finished)", utcnow()
        session.add(ev)
        session.add(HistoryEvent(tenant_id=ev.tenant_id, idea_id=ev.idea_id, revision=ev.revision, kind="evaluated", actor=AI_ACTOR,
                                 note="AI evaluation was interrupted by a restart. Retry it, or continue with manual review."))
    if stale:
        session.commit()
    return len(stale)
