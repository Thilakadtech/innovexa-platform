"""Measurement-planning suggestions (spec section 13: limited AI assistance).

Suggestions are labelled as suggestions and are never stored as metrics, baselines, targets or results. They come
from two places, each labelled with its source:
- the idea's existing AI assessment (value_assessment: value types and evidence the AI said would show value is
  real). No new AI call is made, and the assessment engine is not changed;
- built-in measurement templates per value type (rule-based).
Nothing here invents a historical measurement, a saving, an approval, a verification or a successful POC.
"""
from __future__ import annotations

from sqlmodel import Session, select

from app.models import Evaluation

from .models import Initiative

# value type (AI assessment vocabulary) -> template metric suggestions
TEMPLATES: dict[str, list[dict]] = {
    "time_saved": [
        {"name": "Hours spent per task", "unit": "hours/task", "direction": "decrease", "category": "operational",
         "baseline_method": "Time the current manual process for two weeks (a sample of tasks per person)."},
        {"name": "Processing turnaround time", "unit": "hours", "direction": "decrease", "category": "operational",
         "baseline_method": "Pull start and finish timestamps for the last month from the ticket or workflow tool."},
    ],
    "cost_saved": [
        {"name": "Monthly cost of the process", "unit": "INR/month", "direction": "decrease", "category": "financial",
         "baseline_method": "Take the last three invoices or cost-centre reports for the same line items."},
    ],
    "quality": [
        {"name": "Number of errors", "unit": "per month", "direction": "decrease", "category": "operational",
         "baseline_method": "Count current errors or rework items for four weeks from the defect or support log."},
        {"name": "Defect rate", "unit": "%", "direction": "decrease", "category": "technical",
         "baseline_method": "Defects found / items delivered over the last two releases."},
    ],
    "customer_value": [
        {"name": "Customer satisfaction", "unit": "score (1-5)", "direction": "increase", "category": "customer",
         "baseline_method": "Run a short customer survey before the change (same questions after)."},
        {"name": "Time to resolve customer issues", "unit": "hours", "direction": "decrease", "category": "customer",
         "baseline_method": "Median resolution time over the last month from the support tool."},
    ],
    "new_revenue": [
        {"name": "Revenue generated", "unit": "INR/month", "direction": "increase", "category": "financial",
         "baseline_method": "Zero is a valid baseline only if this product or revenue stream did not exist before; "
                            "otherwise use the last three months of revenue for it."},
        {"name": "Number of new customers", "unit": "customers", "direction": "increase", "category": "customer",
         "baseline_method": "Count from the CRM for the period before launch."},
    ],
    "risk_reduction": [
        {"name": "Incidents", "unit": "per month", "direction": "decrease", "category": "operational",
         "baseline_method": "Count incidents of this type over the last three months from the incident log."},
    ],
    "employee_experience": [
        {"name": "Employee satisfaction with the process", "unit": "score (1-5)", "direction": "increase",
         "category": "employee", "baseline_method": "Short pulse survey of the affected team before the change."},
        {"name": "Time required to find project information", "unit": "minutes/search", "direction": "decrease",
         "category": "employee", "baseline_method": "Ask 5-10 people to log search time for a week."},
    ],
    "reuse": [
        {"name": "Adoption rate", "unit": "% of target teams", "direction": "increase", "category": "operational",
         "baseline_method": "Zero if the solution is new; record the list of target teams now."},
    ],
}
NON_METRIC = [
    {"title": "Working POC", "category": "technical", "stage": "working_poc",
     "evidence": "Demo recording or test report showing the POC works on realistic data."},
    {"title": "Technical feasibility demonstrated", "category": "technical", "stage": None,
     "evidence": "Spike notes, benchmark or architecture review sign-off."},
    {"title": "Hypothesis tested / lessons learned", "category": "learning", "stage": None,
     "evidence": "Experiment write-up: hypothesis, method, result, what changes next."},
]
TARGET_APPROACHES = [
    "Set the target from the measured baseline, not from the original claim (e.g. a 30% reduction on the measured value).",
    "Where no baseline exists yet, agree a provisional target and confirm it once the baseline task finishes.",
    "For a new product, use a dated adoption or revenue target and say how it will be counted.",
    "For a score or range (e.g. response time 2-4 hours), use 'hit a value or range' instead of a percentage.",
]
RISKS = [
    "Comparing periods that are not alike (seasonal peaks, team size changes).",
    "Counting the same benefit twice across linked initiatives.",
    "Treating hours saved as money: hours are capacity released unless a cost really goes away.",
    "Self-reported numbers without a source system or independent check.",
]
QUESTIONS = [
    "Which system or record will the numbers come from, and who can access it?",
    "What would the metric be if this initiative had not happened?",
    "When is the earliest point a fair comparison can be made?",
    "Who, independent of the team, will verify the result?",
]


def _latest_eval(session: Session, idea_id: str):
    return session.exec(select(Evaluation).where(Evaluation.idea_id == idea_id, Evaluation.status == "done")
                        .order_by(Evaluation.created_at.desc(), Evaluation.id.desc())).first()


def suggestions(session: Session, initiative: Initiative) -> dict:
    types: list[str] = []
    ai_value: list[dict] = []
    ai_evidence: list[str] = []
    for idea_id in [s for s in initiative.source_idea_ids.split(",") if s]:
        ev = _latest_eval(session, idea_id)
        va = ((ev.report or {}).get("value_assessment") or {}) if ev else {}
        for item in va.get("items") or []:
            t = item.get("type")
            if t and t not in types:
                types.append(t)
            ai_value.append({"idea_id": idea_id, "type": t, "description": item.get("description", ""),
                             "basis": item.get("basis")})
        ai_evidence += [e for e in va.get("evidence_needed") or [] if e not in ai_evidence]
    existing = {m.name.strip().lower() for m in initiative.metrics}
    metric_ideas, seen = [], set()
    for t in types or ["time_saved", "quality"]:
        for tpl in TEMPLATES.get(t, []):
            if tpl["name"].lower() in existing or tpl["name"] in seen:
                continue
            seen.add(tpl["name"])
            metric_ideas.append({**tpl, "from_value_type": t})
    return {
        "label": "Suggestions only. They are not measurements, targets or results, and nothing is saved until the "
                 "owner adds it and a reviewer confirms it.",
        "source": "ai_assessment_and_templates" if ai_value else "templates",
        "ai_value_reading": ai_value,  # what the AI assessment expected (potential, never an actual result)
        "metrics": metric_ideas[:6],
        "non_metric_outcomes": NON_METRIC,
        "evidence_to_collect": ai_evidence[:6] or [
            "Export from the source system for the baseline period and each result period.",
            "Name of the person who pulled the numbers and the date."],
        "target_approaches": TARGET_APPROACHES,
        "measurement_risks": RISKS,
        "questions": QUESTIONS,
    }
