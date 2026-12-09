"""Runs an evaluation for an idea revision and stores it with provenance."""
from __future__ import annotations

import logging
import re
from typing import Optional

from sqlmodel import Session

from ..company import active_profile, as_dict, priorities, reference_pattern
from ..departments import idea_departments
from ..rubric import active_rubric, find_version, rubric_for_idea
from ..secrets_store import company_credentials
from ..config import (AI_ACTOR, AI_FALLBACK_TO_OFFLINE, CRITERIA, DEPARTMENTS, IDEA_TYPE_KEYS, INNOVATION_TEXT_FIELDS,
                      PROMPT_VERSION, RUBRIC_VERSION)
from ..models import Evaluation, HistoryEvent, Idea, utcnow
from ..tenancy import bind_tenant
from pydantic import ValidationError

from .context import AssessmentContext, ContextError, build_context
from .providers import PROVIDERS, ProviderError, resolve
from .schema import AIReport, CriterionRating
from .validate import has_errors, summary as val_summary, validate_report

log = logging.getLogger(__name__)
WEIGHTS = {c["key"]: c["weight"] for c in CRITERIA}
IDEA_FIELDS = ("title", "department", "description", "expected_impact", "problem", "solution",
               "affected_people", "evidence", "target_customer", "market_opportunity", "revenue_model") + INNOVATION_TEXT_FIELDS


def compute_score(report: AIReport, criteria: Optional[list[dict]] = None) -> Optional[float]:
    """sum(weight x rating / 5) over the rubric's criteria, one decimal. None ("Incomplete assessment")
    if any criterion is Unknown. Never taken from the model. `criteria` = the company's rubric version."""
    w = {c["key"]: float(c["weight"]) for c in criteria} if criteria else WEIGHTS
    if abs(sum(w.values()) - 100) > 0.05:
        raise ValueError(f"Rubric weights total {sum(w.values()):g}, not 100")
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


def create_pending(session: Session, idea: Idea, provider: Optional[str], revision: Optional[int] = None) -> Evaluation:
    """Pin every input version now (revision, its snapshot row, company profile version, rubric, prompt), so the
    background job assesses exactly what was requested even if the idea or the profile changes meanwhile."""
    from .context import revision_snapshot
    rev = revision or idea.revision
    snap = revision_snapshot(session, idea.id, rev)
    ev = Evaluation(idea_id=idea.id, revision=rev, revision_id=snap.id if snap else None,
                    requested_provider=provider or "auto", rubric_version=rubric_for_idea(session, idea)["version"],
                    prompt_version=PROMPT_VERSION, profile_version=active_profile(session).version)
    session.add(ev)
    session.commit()
    session.refresh(ev)
    return ev


def store_report(ev: Evaluation, report: AIReport, profile: Optional[dict] = None) -> None:
    """Legacy path (demo seed): sanitise and score an offline report without a full context."""
    report = sanitise(report, ev.idea_id, profile)
    if profile:
        ev.profile_version = profile.get("version")
    if report.problem_validation:
        report.problem_validation.status = "not_validated"
        report.problem_validation.status_source = "No authorised person has validated this problem yet."
    ev.report = report.model_dump()
    ev.weighted_score = compute_score(report, profile.get("rubric") if profile else None)
    ev.complete = ev.weighted_score is not None
    ev.missing_criteria = [c.key for c in report.criteria if c.rating is None]
    ev.alignment_class = report.strategic_alignment.classification if report.strategic_alignment else None
    ev.problem_status = report.problem_validation.status if report.problem_validation else None
    ev.validation_status, ev.fallback = "valid", False


def score_note(ev: Evaluation) -> str:
    if ev.complete:
        total = f"{ev.weighted_score}/100"
    else:
        total = "Incomplete assessment (Unknown: " + (", ".join(ev.missing_criteria or []) or "some criteria") + ")"
    prof = f", company profile v{ev.profile_version}" if ev.profile_version else ""
    fb = " [offline fallback]" if ev.fallback else ""
    return f"{total} by {ev.provider} ({ev.model}){fb}, r{ev.revision}, {ev.rubric_version}, {ev.prompt_version}{prof}"


def _attempt(p, ctx: AssessmentContext, model: Optional[str], tried: Optional[list] = None):
    """One provider call + validation. Returns (report, issues, settings). The settings of every live attempt
    (including failed ones) are appended to `tried`, so a fallback still shows what was sent to the provider."""
    settings: dict = {}
    if tried is not None:
        tried.append(settings)
    try:
        report = p.evaluate(ctx.fields(), model, settings)
    except Exception as exc:
        settings["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        raise
    report, issues = validate_report(report, ctx, live=p.name != "offline")
    return report, issues, settings


def _finish(ev: Evaluation, ctx: AssessmentContext, report: AIReport, issues: list[dict], settings: dict,
            provider_name: str, model: str) -> None:
    ev.report = report.model_dump()
    ev.weighted_score = compute_score(report, list(ctx.rubric))
    ev.complete = ev.weighted_score is not None
    ev.missing_criteria = [c.key for c in report.criteria if c.rating is None]
    ev.alignment_class = report.strategic_alignment.classification if report.strategic_alignment else None
    ev.problem_status = report.problem_validation.status if report.problem_validation else None
    ev.profile_version = ctx.profile.get("version")
    ev.rubric_version, ev.prompt_version, ev.revision_id = ctx.rubric_version, ctx.prompt_version, ctx.revision_id
    ev.generation_settings = {**settings, "provider": provider_name, "model": model}
    ev.input_manifest = ctx.manifest()
    ev.input_hash = ctx.input_hash(provider_name, model, settings)
    ev.validation_issues = issues


def run_evaluation(engine, evaluation_id: int, provider: Optional[str] = None, model: Optional[str] = None) -> None:
    """Background job. Receives only immutable ids, opens its own session inside the evaluation's tenant and
    reloads its own data. A failure never loses the idea; it can be retried.

    Live replies must pass validation; an invalid reply is retried once, then the labelled offline rubric is
    used (if AI_FALLBACK_TO_OFFLINE), with the reason recorded. Nothing malformed is shown as a valid score."""
    with Session(engine) as session:
        ev = session.get(Evaluation, evaluation_id)
        bind_tenant(session, ev.tenant_id)  # the job works only inside the idea's tenant
        idea = session.get(Idea, ev.idea_id)
        note = None
        try:
            ctx = build_context(session, ev)
        except ContextError as exc:
            ctx = None
            ev.status, ev.error, ev.validation_status = "failed", str(exc), "failed"
        if ctx is not None:
            with company_credentials(session):
                try:
                    p = resolve(provider or ev.requested_provider)
                    used_model = p.model(model)
                    report = issues = settings = None
                    failure = None
                    tried: list[dict] = []
                    for attempt in range(2 if p.name != "offline" else 1):
                        try:
                            report, issues, settings = _attempt(p, ctx, model, tried)
                        except (ValidationError, ValueError) as exc:  # malformed JSON or schema mismatch
                            failure = f"invalid response ({type(exc).__name__}: {str(exc)[:200]})"
                            log.warning("Evaluation %s attempt %s: %s", evaluation_id, attempt + 1, failure)
                            report = None
                            continue
                        except ProviderError as exc:  # already plain language (limits, configuration)
                            failure = f"could not be used: {str(exc)[:400]}"
                            report = None
                            break
                        except Exception as exc:  # provider failure (network, quota, auth): no extra retry here
                            failure = f"{type(exc).__name__}: {str(exc)[:200]}"
                            report = None
                            break
                        if not has_errors(issues):
                            failure = None
                            break
                        failure = "response failed validation (" + (val_summary(issues) or "") + ")"
                        log.warning("Evaluation %s attempt %s: %s", evaluation_id, attempt + 1, failure)
                        report = None
                    if report is None:
                        if not AI_FALLBACK_TO_OFFLINE or p.name == "offline":
                            raise RuntimeError(f"{p.label}: {failure}")
                        rejected = issues or []
                        note = f"{p.label} {failure}; the offline rubric was used instead. This is not a live AI result."
                        p = PROVIDERS["offline"]
                        used_model = p.model()
                        report, issues, settings = _attempt(p, ctx, None)
                        settings = {**settings, "live_attempts": tried}
                        issues = [{**i, "message": f"Rejected AI reply: {i['message']}"} for i in rejected
                                  if i["level"] == "error"] + issues
                        ev.validation_status, ev.fallback = "fallback", True
                    else:
                        ev.fallback = False
                        ev.validation_status = "valid_with_warnings" if issues else "valid"
                    _finish(ev, ctx, report, issues, settings, p.label if p.custom else p.name, used_model)
                    ev.provider, ev.model, ev.status, ev.error = (p.label if p.custom else p.name), used_model, "done", note
                except Exception as exc:
                    log.exception("Evaluation %s failed", evaluation_id)
                    ev.status, ev.error, ev.validation_status = "failed", f"{type(exc).__name__}: {str(exc)[:500]}", "failed"
        ev.completed_at = utcnow()
        session.add(ev)
        session.add(HistoryEvent(
            idea_id=ev.idea_id, revision=ev.revision, kind="evaluated", actor=AI_ACTOR,
            note=(score_note(ev) if ev.status == "done"
                  else f"AI unavailable: {ev.error}. The idea is saved; retry or continue with manual review."),
        ))
        session.commit()


def explain_difference(a: Evaluation, b: Evaluation) -> list[str]:
    """Plain-language reasons two assessment runs can differ, from their recorded inputs."""
    ma, mb = a.input_manifest or {}, b.input_manifest or {}
    out: list[str] = []
    if not ma or not mb:
        out.append("One of the runs is from before inputs were recorded (prompt-v5); only its revision, rubric, "
                   "prompt, profile version and model can be compared.")
    if a.revision != b.revision:
        out.append(f"Different idea revision (r{a.revision} vs r{b.revision}).")
    elif ma and mb and ma.get("revision_sha256") != mb.get("revision_sha256"):
        out.append("The revision's text differs.")
    if a.profile_version != b.profile_version:
        out.append(f"Different company profile version (v{a.profile_version} vs v{b.profile_version}).")
    if a.rubric_version != b.rubric_version or (ma and mb and ma.get("rubric_weights") != mb.get("rubric_weights")):
        out.append(f"Different scoring rubric ({a.rubric_version} vs {b.rubric_version}).")
    if a.prompt_version != b.prompt_version:
        out.append(f"Different prompt ({a.prompt_version} vs {b.prompt_version}).")
    if (a.provider, a.model) != (b.provider, b.model):
        out.append(f"Different model or provider ({a.provider} {a.model} vs {b.provider} {b.model}).")
    if bool(a.fallback) != bool(b.fallback):
        out.append("One run is an offline fallback because the AI reply failed or was invalid.")
    ga = {k: v for k, v in (a.generation_settings or {}).items() if k not in ("provider", "model")}
    gb = {k: v for k, v in (b.generation_settings or {}).items() if k not in ("provider", "model")}
    if ga and gb and ga != gb:
        out.append("Different generation settings.")

    def srcs(m, kind):
        return {(x["id"], x.get("sha256"), x.get("status")) for x in m.get("sources", []) if x["kind"] == kind}
    for kind, label in (("idea_document", "attached documents"), ("company_evidence", "company evidence"),
                        ("validation", "validation evidence"), ("company_priority", "company priorities")):
        if ma and mb and srcs(ma, kind) != srcs(mb, kind):
            out.append(f"Different {label}.")
    if not out:
        if a.input_hash and a.input_hash == b.input_hash and a.provider != "offline":
            out.append("Identical inputs and settings: the difference comes from model variation.")
        elif a.provider == "offline" and b.provider == "offline":
            out.append("Identical inputs to the deterministic offline rubric.")
        else:
            out.append("No recorded input differs.")
    return out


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
