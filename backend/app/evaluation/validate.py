"""Response validation for every assessment (assessment engine v2).

A model reply is only shown as a successful assessment when it passes these checks. Errors reject the reply
(the service retries once, then uses the labelled offline fallback); warnings are repaired and recorded.

Errors (reject):
- a criterion of the rubric is missing, duplicated or unknown;
- any text mentions another idea's id (cross-idea contamination);
- rubric weights do not total 100.
Warnings (repair and record):
- references that do not resolve to a permitted source of THIS run are removed;
- raw source ids written into prose are replaced by plain words;
- strategic priorities not in the company profile are dropped;
- the alignment class must fit the evidence (insufficient_context without priorities; strong needs a direct link);
- "company_verified" claims must cite verified company evidence or a validation record;
- figures (%, hours, money) that appear in no source are flagged as unsupported;
- rated criteria without any reference are flagged.
The backend always sets the problem-validation status (from human records) and the alignment basis.
"""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel

from ..config import DEPARTMENTS
from .context import AssessmentContext
from .schema import AIReport, CriterionRating

IDEA_ID = re.compile(r"\bIDEA-\d+\b")
FIGURE = re.compile(r"(?:₹|inr|rs\.?|\$|usd|eur)\s?\d[\d,.]*\s*(?:lakh|crore|k|m)?|\d[\d,.]*\s*(?:%|percent|hours?|hrs|lakh|crore)",
                    re.I)


def _issue(level: str, code: str, message: str) -> dict:
    return {"level": level, "code": code, "message": message}


def _walk_strings(obj, fn, path=""):
    """Apply fn(path, str) -> str to every string in a pydantic model / dict / list, in place."""
    if isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, str):
                obj[i] = fn(path, v)
            else:
                _walk_strings(v, fn, path)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str):
                obj[k] = fn(f"{path}.{k}", v)
            else:
                _walk_strings(v, fn, f"{path}.{k}")
    elif isinstance(obj, BaseModel):
        for k in type(obj).model_fields:
            v = getattr(obj, k)
            if isinstance(v, str):
                setattr(obj, k, fn(f"{path}.{k}", v))
            elif v is not None:
                _walk_strings(v, fn, f"{path}.{k}")


def friendly(ctx: AssessmentContext, source_id: str) -> str:
    s = next((x for x in ctx.sources if x.id == source_id), None)
    if not s:
        return "an unlisted source"
    if s.kind == "idea_field":
        return f"the idea's {source_id.split('.', 1)[1].replace('_', ' ')}"
    if s.kind == "idea_document":
        return f"the attached document \"{s.label.split(': ', 1)[-1]}\""
    if s.kind == "company_context":
        return "the company profile"
    if s.kind == "company_priority":
        return f"the \"{s.label.split(': ', 1)[-1]}\" priority"
    if s.kind == "problem_statement":
        return f"the linked problem statement \"{s.label.split(': ', 1)[-1]}\""
    if s.kind == "problem_evidence":
        return "the evidence filed with the linked problem"
    return s.label


def validate_report(report: AIReport, ctx: AssessmentContext, live: bool) -> tuple[AIReport, list[dict]]:
    issues: list[dict] = []
    permitted = ctx.permitted()
    rubric = list(ctx.rubric)
    weights = {c["key"]: float(c["weight"]) for c in rubric}
    if abs(sum(weights.values()) - 100) > 0.05:
        issues.append(_issue("error", "weights", f"Rubric {ctx.rubric_version} weights total {sum(weights.values()):g}, not 100"))

    # ---- criteria: exactly the rubric's keys
    keys = [c.key for c in report.criteria]
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    unknown = sorted(set(keys) - set(weights))
    missing = [k for k in weights if k not in keys]
    if dupes:
        issues.append(_issue("error", "duplicate_criteria", f"Criteria returned more than once: {', '.join(dupes)}"))
    if unknown:
        issues.append(_issue("error" if live else "warning", "unknown_criteria",
                             f"Criteria not in the rubric: {', '.join(unknown)}"))
    if missing:
        builtin_only = all(k not in {"impact", "alignment", "feasibility", "cost_effectiveness", "effort", "risk"} for k in missing)
        if live or not builtin_only:
            issues.append(_issue("error", "missing_criteria", f"Missing criteria: {', '.join(missing)}"))
    got = {c.key: c for c in report.criteria}
    report.criteria = [got.get(c["key"]) or CriterionRating(
        key=c["key"], rating=None, confidence="low",
        rationale="Not assessed by this evaluator (a live AI model can rate custom criteria).")
        for c in rubric]

    # ---- cross-idea contamination: no other idea id anywhere in the reply
    foreign: set[str] = set()

    def find_foreign(_p, s):
        foreign.update(i for i in IDEA_ID.findall(s) if i != ctx.idea_id)
        return s
    _walk_strings(report, find_foreign)
    corpus_ids = {i for s in ctx.sources for i in IDEA_ID.findall(s.text)}
    if foreign - corpus_ids:  # an id the selected idea's own sources never mention: content from elsewhere
        issues.append(_issue("error", "cross_idea_reference",
                             f"The reply refers to other idea(s) {', '.join(sorted(foreign - corpus_ids))}; "
                             f"only {ctx.idea_id} was assessed"))
    if foreign & corpus_ids:
        issues.append(_issue("warning", "mentions_other_idea",
                             f"Mentions {', '.join(sorted(foreign & corpus_ids))}, which the submission itself names"))

    # ---- references must resolve to this run's sources
    dropped: set[str] = set()

    def keep(refs: list[str]) -> list[str]:
        out = []
        for r in dict.fromkeys(refs or []):
            (out.append(r) if r in permitted else dropped.add(r))
        return out
    for c in report.criteria:
        c.references = keep(c.references)
        if c.rating is not None and not c.references:
            issues.append(_issue("warning", "no_reference", f"{c.key} is rated without citing a source"))
    sa, pv = report.strategic_alignment, report.problem_validation
    if sa:
        for p in sa.priorities:
            p.references = keep(p.references)
    if pv:
        for cl in pv.evidence:
            cl.references = keep(cl.references)
    va = report.value_assessment
    if va:
        for it in va.items:
            it.references = keep(it.references)
    if dropped:
        issues.append(_issue("warning", "unresolved_reference",
                             f"Removed references that are not sources of this assessment: {', '.join(sorted(dropped))}"))

    # ---- raw ids in prose -> plain words (they confused readers, e.g. "IDEA-013.problem")
    ids = sorted(permitted | dropped, key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(i) for i in ids)) if ids else None

    own = re.compile(rf"\b{re.escape(ctx.idea_id)}\.([A-Za-z][\w-]*)")
    prof = re.compile(r"\bPROFILE-v\d+\.([A-Za-z][\w-]*)")
    # Bare priority ids, e.g. "AI adoption (priority-01)": drop the bracketed id (the label is already there),
    # otherwise use the priority's label.
    bare_paren = re.compile(r"\s*\((?:priority-\d+(?:,\s*)?)+\)")
    bare = re.compile(r"\bpriority-\d+\b")
    pri_ids = {i.rsplit(".", 1)[-1]: i for i in ids if ".priority-" in i}

    def pri_label(m):
        sid = pri_ids.get(m.group(0))
        return friendly(ctx, sid) if sid else "a company priority"

    def plain(path, s):
        if path.endswith("references") or ".references" in path:
            return s
        if pattern is not None:
            s = pattern.sub(lambda m: friendly(ctx, m.group(0)), s)
        s = own.sub(lambda m: "an attached document" if m.group(1).startswith("att-")
                    else f"the idea's {m.group(1).replace('_', ' ')} (not provided)", s)
        s = prof.sub(lambda m: "the company profile", s)
        return bare.sub(pri_label, bare_paren.sub("", s))
    for c in report.criteria:
        c.rationale = plain("", c.rationale)
        c.missing_evidence = [plain("", x) for x in c.missing_evidence]
        c.assumptions = [plain("", x) for x in c.assumptions]
    for obj in (report.idea_understanding, report.improvements, report.business_case, report.value_assessment):
        if obj is not None:
            _walk_strings(obj, plain)
    if sa:
        sa.explanation = plain("", sa.explanation)
        for p in sa.priorities:
            p.rationale = plain("", p.rationale)
    if pv:
        for name in ("problem", "who_experiences", "company_relevance", "frequency", "current_impact", "conclusion"):
            setattr(pv, name, plain("", getattr(pv, name)))
        pv.missing_evidence = [plain("", x) for x in pv.missing_evidence]
        pv.next_steps = [plain("", x) for x in pv.next_steps]
        for cl in pv.evidence:
            cl.statement = plain("", cl.statement)
    for name in ("summary", "uncertainty", "recommended_next_step"):
        setattr(report, name, plain("", getattr(report, name)))
    report.assumptions = [plain("", x) for x in report.assumptions]
    report.missing_information = [plain("", x) for x in report.missing_information]

    # ---- company priorities and alignment class
    pids = {s.id.split(".", 1)[1] for s in ctx.by_kind("company_priority")}
    bad = [p.priority_id for p in report.strategic_priorities if p.priority_id not in pids]
    report.strategic_priorities = [p for p in report.strategic_priorities if p.priority_id in pids]
    if sa:
        bad += [p.priority_id for p in sa.priorities if p.priority_id not in pids]
        sa.priorities = [p for p in sa.priorities if p.priority_id in pids]
    if bad:
        issues.append(_issue("warning", "unknown_priority", f"Dropped priorities not in the company profile: {', '.join(sorted(set(bad)))}"))
    if sa:
        if not pids and sa.classification != "insufficient_context":
            issues.append(_issue("warning", "alignment_without_priorities",
                                 f"'{sa.classification}' alignment changed to insufficient company context: the profile has no priorities"))
            sa.classification = "insufficient_context"
        elif sa.classification == "strong" and not any(p.connection == "direct" for p in sa.priorities):
            issues.append(_issue("warning", "strong_without_direct_link",
                                 "Strong alignment needs at least one direct link to a priority; shown as moderate"))
            sa.classification = "moderate"
        proposed = [s for s in ctx.by_kind("company_priority") if "propos" in (s.status or "").lower()]
        sa.basis = (f"Company profile v{ctx.profile.get('version')} entered by an administrator: company context, "
                    "not evidence that a problem exists"
                    + (f"; {len(proposed)} priorit{'y is' if len(proposed) == 1 else 'ies are'} marked proposed, not approved"
                       if proposed else "") + ".")

    # ---- problem validation: humans set the status; the model may not self-verify
    if pv:
        verified = {s.id for s in ctx.by_kind("company_evidence") if s.status == "verified"} | {s.id for s in ctx.by_kind("validation")}
        for cl in pv.evidence:
            if cl.kind == "company_verified" and not (set(cl.references) & verified):
                cl.kind = "supporting_evidence" if cl.references else "employee_claim"
                issues.append(_issue("warning", "unverified_claim_marked_verified",
                                     "A statement was labelled company-verified without verified company evidence; relabelled"))
        status, why = ctx.problem_status()
        pv.status, pv.status_source = status, why

    # ---- figures that appear in no source
    corpus = " ".join(s.text for s in ctx.sources).lower()
    unsupported: set[str] = set()

    def figures(_p, s):
        for f in FIGURE.findall(s):
            num = re.sub(r"[^\d.]", "", f)
            if num and num not in re.sub(r"[,]", "", corpus):
                unsupported.add(f.strip())
        return s
    for c in report.criteria:
        figures("", c.rationale)
    if report.business_case:
        _walk_strings(report.business_case, figures)
    if report.value_assessment:
        _walk_strings(report.value_assessment, figures)
    if pv:
        figures("", pv.current_impact)
        figures("", pv.frequency)
    if unsupported:
        issues.append(_issue("warning", "unsupported_figure",
                             f"Figures not found in any source (treat as unverified): {', '.join(sorted(unsupported)[:6])}"))

    allowed = list(ctx.departments) or DEPARTMENTS
    report.suggested_departments = [d for d in report.suggested_departments if d.department in allowed]
    set_evidence_confidence(report, ctx)
    return report, issues


CONFIDENCE_LEVELS = ("low", "medium", "high")


def source_level(src, criterion: str, direct: set) -> int:
    """Evidence strength of one cited source: 2 high, 1 medium, 0 low."""
    if src.kind == "validation" or (src.kind == "company_evidence" and src.status == "verified"):
        return 2  # checked by authorised people / verified company evidence
    if src.kind == "company_priority" and criterion == "alignment":
        return 2 if src.id.rsplit(".", 1)[-1] in direct else 1
    if src.kind in ("problem_statement", "problem_evidence"):
        # A linked problem's evidence raises confidence only once an authorised person validated the problem.
        return 1 if src.status in ("validated", "partially_validated") or "validated by an authorised" in src.status else 0
    if src.kind in ("idea_document", "company_evidence", "company_context", "company_priority"):
        return 1  # a document or company context, not yet verified
    return 0      # the employee's own description


def set_evidence_confidence(report: AIReport, ctx: AssessmentContext) -> None:
    """Each criterion's confidence is computed from the sources its rating cites (never the model's opinion), so
    the same evidence always gives the same level, for every provider and the offline rubric:
    high = verified company evidence or a validation record (alignment: a priority the idea directly supports);
    medium = an attached document, company evidence awaiting verification or the company profile;
    low = only the employee's own description, or nothing cited. Unknown ratings are low."""
    by_id = {s.id: s for s in ctx.sources}
    sa = report.strategic_alignment
    direct = {p.priority_id for p in (sa.priorities if sa else []) if p.connection == "direct"}
    for c in report.criteria:
        if c.rating is None:
            c.confidence = "low"
            continue
        lv = max((source_level(by_id[r], c.key, direct) for r in c.references if r in by_id), default=0)
        c.confidence = CONFIDENCE_LEVELS[lv]


def has_errors(issues: list[dict]) -> bool:
    return any(i["level"] == "error" for i in issues)


def summary(issues: list[dict]) -> Optional[str]:
    errs = [i["message"] for i in issues if i["level"] == "error"]
    return "; ".join(errs)[:500] if errs else None
