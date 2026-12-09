"""Readable evidence for one evaluation: every reference it cites, resolved against the inputs THAT run used
(its revision snapshot, its profile version, the documents and validation records it saw). Old runs therefore
keep showing what they were judged on, even after the idea or the company profile changed."""
from __future__ import annotations

from sqlmodel import Session

from ..company import IDEA_FIELD_LABELS, _clip, resolve_references
from ..models import Attachment, Evaluation, Idea, ProblemValidation
from .context import EVIDENCE_PREFIX, VALIDATION_PREFIX, is_profile_ref, revision_snapshot

STATUS_LABEL = {"verified": "verified", "unverified": "not verified", "disputed": "disputed"}


def report_refs(report: dict | None) -> list[str]:
    r = report or {}
    refs = [x for c in r.get("criteria") or [] for x in (c.get("references") or [])]
    refs += [x for p in (r.get("strategic_alignment") or {}).get("priorities") or [] for x in (p.get("references") or [])]
    refs += [x for c in (r.get("problem_validation") or {}).get("evidence") or [] for x in (c.get("references") or [])]
    return list(dict.fromkeys(refs))


def resolve_for_evaluation(session: Session, ev: Evaluation) -> dict[str, dict]:
    refs = report_refs(ev.report)
    out = resolve_references(session, None, [r for r in refs if is_profile_ref(r)])
    snap = revision_snapshot(session, ev.idea_id, ev.revision)
    if snap is not None:
        fields = {"title": snap.title, "description": snap.description, "expected_impact": snap.expected_impact,
                  **(snap.details or {})}
    else:
        live = session.get(Idea, ev.idea_id)
        fields = {"title": live.title, "description": live.description, "expected_impact": live.expected_impact,
                  **(live.details or {})} if live else {}
    for ref in refs:
        head, _, part = ref.partition(".")
        if head == ev.idea_id and part.startswith("att-"):
            a = session.get(Attachment, part)
            if a and a.idea_id == ev.idea_id:
                out[ref] = {"kind": "document", "label": f"Attached document: {a.filename}", "quote": _clip(a.text or "", 200),
                            "status": "supplied by the employee, not verified", "attachment_id": a.id}
        elif head == ev.idea_id and fields.get(part):
            out[ref] = {"kind": "idea", "label": f"From the idea: {IDEA_FIELD_LABELS.get(part, part)}",
                        "quote": _clip(fields[part]), "status": "employee claim", "revision": ev.revision}
        elif head == EVIDENCE_PREFIX:
            a = session.get(Attachment, part)
            if a and a.purpose == "company":
                out[ref] = {"kind": "company_evidence", "label": f"Company evidence: {a.filename}",
                            "quote": _clip(a.text or "", 200),
                            "status": STATUS_LABEL.get(a.validation_status or "unverified", a.validation_status)}
        elif head == VALIDATION_PREFIX and part.isdigit():
            v = session.get(ProblemValidation, int(part))
            if v and v.idea_id == ev.idea_id:
                out[ref] = {"kind": "validation", "label": f"Validation by {v.actor_name} ({v.source.replace('_', ' ')})",
                            "quote": _clip(v.note), "status": v.status.replace("_", " ")}
    return out
