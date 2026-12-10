"""The exact, isolated input of one assessment run (assessment engine v2, prompt-v5).

Everything the evaluator may see is assembled here, from immutable identifiers stored on the Evaluation row:
tenant, idea id, revision number (and its snapshot row), company profile version, rubric version, prompt version.
The background job reloads its own data inside its own tenant; nothing is shared between runs (each run gets a
fresh deep copy), so concurrent assessments cannot mix context.

Four kinds of information are kept apart and labelled, so the model (and the reader) can tell them apart:
- company context  (the company profile: what the company is and wants; NOT proof that a problem exists)
- company evidence (company documents an administrator classified as evidence; verified or not)
- idea evidence    (the selected revision's own fields and the documents attached to the idea)
- validation evidence (records made by authorised people about this idea's problem)
- problem statements (prompt-v8): the filed Problem Statements the idea is linked to, with the filer's evidence and
  files. They are the filer's claims until an authorised person validates the problem; validation records of a
  linked problem count as validation evidence for the idea.

Related or duplicate ideas are deliberately NOT included: they are never the selected idea's evidence.
A missing source is reported in `missing`, never replaced with something else.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional

from sqlmodel import Session, select

from ..company import active_profile, as_dict, priorities, source as profile_source
from ..config import IDEA_TYPE_KEYS, INNOVATION_META_FIELDS, INNOVATION_TEXT_FIELDS, PROFILE_SOURCE, PROMPT_VERSION
from ..departments import idea_departments
from ..models import Attachment, CompanyProfile, Evaluation, Idea, IdeaRevision, ProblemValidation
from ..rubric import active_rubric, find_version

IDEA_FIELDS = ("title", "department", "description", "expected_impact", "problem", "solution",
               "affected_people", "evidence", "target_customer", "market_opportunity", "revenue_model") + INNOVATION_TEXT_FIELDS
CITABLE_FIELDS = tuple(f for f in IDEA_FIELDS if f != "department")
MAX_IDEA_DOC_CHARS = 40_000       # all idea documents together
MAX_COMPANY_EVIDENCE_CHARS = 15_000
EVIDENCE_PREFIX = "EVIDENCE"
VALIDATION_PREFIX = "VALIDATION"
PROBLEM_PREFIX = "PROBLEM"
MAX_PROBLEM_DOC_CHARS = 12_000
STATUS_RANK = {"validated": 4, "partially_validated": 3, "not_required": 2, "disputed": 1, "not_validated": 0}


class ContextError(RuntimeError):
    """A required input could not be loaded. The run fails visibly instead of using other content."""


@dataclass(frozen=True)
class Source:
    id: str              # the reference a rationale cites
    kind: str            # idea_field | idea_document | company_context | company_priority | company_evidence | validation
    label: str
    text: str
    origin: str = ""     # who supplied it
    status: str = ""     # employee-supplied | company context | unverified | verified | disputed | <validation status>
    sha256: str = ""
    created_at: Optional[str] = None
    origin_kind: str = ""  # validation records: "idea" or "problem:<PRB id>"; problem sources: "problem:<PRB id>"


@dataclass(frozen=True)
class AssessmentContext:
    tenant_id: str
    idea_id: str
    revision: int
    revision_id: Optional[int]
    prompt_version: str
    rubric_version: str
    rubric: tuple
    profile: dict
    departments: tuple
    idea: dict                      # the selected revision's own fields
    sources: tuple = field(default_factory=tuple)
    missing: tuple = field(default_factory=tuple)

    # ---------------------------------------------------------------- views

    def permitted(self) -> set[str]:
        return {s.id for s in self.sources}

    def by_kind(self, *kinds: str) -> list[Source]:
        return [s for s in self.sources if s.kind in kinds]

    def problem_status(self) -> tuple[str, str]:
        """(status, explanation). Only people set it; the latest record wins. No record = not validated.
        The idea's own validation records come first; without any, the status is inherited from the linked problem
        statements (the strongest latest status among them)."""
        recs = self.by_kind("validation")
        own = [s for s in recs if s.origin_kind == "idea"]
        if own:
            last = own[-1]
            return last.status, f"Set by {last.origin} ({last.created_at[:10] if last.created_at else 'date unknown'})."
        latest: dict[str, Source] = {}
        for s in recs:
            if s.origin_kind.startswith("problem:"):
                latest[s.origin_kind] = s
        if latest:
            best = max(latest.values(), key=lambda s: STATUS_RANK.get(s.status, 0))
            pid = best.origin_kind.split(":", 1)[1]
            return best.status, (f"Inherited from problem statement {pid}: set by {best.origin} "
                                 f"({best.created_at[:10] if best.created_at else 'date unknown'}).")
        if self.by_kind("problem_statement"):
            return "not_validated", "The linked problem statement has evidence from its filer but no authorised person has validated it yet."
        return "not_validated", "No authorised person has validated this problem yet."

    def fields(self) -> dict:
        """The dict every provider receives (a fresh copy per call). Keys starting with "_" are trusted
        configuration or labelled evidence; the rest is the untrusted submission."""
        d = copy.deepcopy(self.idea)
        d["id"], d["revision"] = self.idea_id, self.revision
        d["_profile"] = copy.deepcopy({**self.profile, "departments": list(self.departments), "rubric": list(self.rubric)})
        d["_documents"] = [s.__dict__.copy() for s in self.by_kind("idea_document")]
        d["_company_evidence"] = [s.__dict__.copy() for s in self.by_kind("company_evidence")]
        d["_validations"] = [s.__dict__.copy() for s in self.by_kind("validation")]
        d["_problems"] = [s.__dict__.copy() for s in self.by_kind("problem_statement", "problem_evidence")]
        d["_permitted"] = sorted(self.permitted())
        d["_missing"] = list(self.missing)
        return d

    def manifest(self) -> dict:
        """What this run used, stored on the evaluation and used to explain differences between runs."""
        content = json.dumps(self.idea, sort_keys=True, ensure_ascii=False)
        return {
            "tenant_id": self.tenant_id, "idea_id": self.idea_id, "revision": self.revision,
            "revision_id": self.revision_id, "revision_sha256": hashlib.sha256(content.encode()).hexdigest(),
            "profile_version": self.profile.get("version"), "rubric_version": self.rubric_version,
            "rubric_weights": {c["key"]: c["weight"] for c in self.rubric}, "prompt_version": self.prompt_version,
            "sources": [{"id": s.id, "kind": s.kind, "label": s.label, "status": s.status, "origin": s.origin,
                         "sha256": s.sha256, "created_at": s.created_at}
                        for s in self.sources if s.kind not in ("idea_field",)],
            "missing": list(self.missing),
        }

    def input_hash(self, provider: str, model: str, settings: dict) -> str:
        blob = json.dumps({"m": self.manifest(), "provider": provider, "model": model, "settings": settings},
                          sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()


def _sha(text: str) -> str:
    return hashlib.sha256((text or "").encode()).hexdigest()


def _iso(dt) -> Optional[str]:
    return dt.isoformat() if dt else None


def load_profile(session: Session, version: Optional[int]) -> tuple[dict, Optional[str]]:
    """The pinned company profile version (the one current when the assessment was requested)."""
    if version:
        p = session.exec(select(CompanyProfile).where(CompanyProfile.version == version)).first()
        if p:
            return as_dict(p), None
        return as_dict(active_profile(session)), f"Company profile v{version} was not found; the active version was used."
    return as_dict(active_profile(session)), None


def revision_snapshot(session: Session, idea_id: str, revision: int) -> Optional[IdeaRevision]:
    return session.exec(select(IdeaRevision).where(IdeaRevision.idea_id == idea_id,
                                                   IdeaRevision.revision == revision)
                        .order_by(IdeaRevision.id.desc())).first()


def build_context(session: Session, ev: Evaluation) -> AssessmentContext:
    """Load everything for one evaluation, scoped to its tenant (the caller binds the session to ev.tenant_id)."""
    missing: list[str] = []
    snap = revision_snapshot(session, ev.idea_id, ev.revision)
    if snap is not None:
        idea = {"title": snap.title, "department": snap.department, "description": snap.description,
                "expected_impact": snap.expected_impact, "idea_type": snap.idea_type, **(snap.details or {})}
        revision_id = snap.id
    else:
        live = session.get(Idea, ev.idea_id)
        if live is None or live.revision != ev.revision:
            raise ContextError(f"Revision {ev.revision} of {ev.idea_id} has no saved snapshot; it cannot be assessed "
                               "without substituting other content.")
        idea = {"title": live.title, "department": live.department, "description": live.description,
                "expected_impact": live.expected_impact, "idea_type": live.idea_type, **(live.details or {})}
        revision_id = None
        missing.append("No revision snapshot row; the idea's current fields (same revision number) were used.")
    idea = {k: v for k, v in idea.items()
            if (k in IDEA_FIELDS or k == "idea_type" or k in INNOVATION_META_FIELDS) and v not in (None, "", [])}
    if idea.get("idea_type") not in IDEA_TYPE_KEYS:
        idea.pop("idea_type", None)

    profile, note = load_profile(session, ev.profile_version)
    if note:
        missing.append(note)
    rv = find_version(session, ev.rubric_version) if ev.rubric_version else None
    if rv is None:
        rv = active_rubric(session)
        missing.append(f"Rubric {ev.rubric_version} was not found; {rv['version']} was used.")

    sources: list[Source] = []
    for f in CITABLE_FIELDS:
        if idea.get(f):
            sources.append(Source(id=f"{ev.idea_id}.{f}", kind="idea_field", label=f"Idea field: {f}",
                                  text=str(idea[f]), origin="employee", status="employee-supplied"))
    # Idea documents attached up to and including this revision.
    budget = MAX_IDEA_DOC_CHARS
    docs = session.exec(select(Attachment).where(Attachment.idea_id == ev.idea_id, Attachment.purpose == "idea")
                        .order_by(Attachment.created_at, Attachment.id)).all()
    for a in docs:
        if a.linked_revision is not None and a.linked_revision > ev.revision:
            continue
        if not a.text:
            missing.append(f"Attached file {a.filename} has no readable text ({a.note or 'no text extracted'}).")
            continue
        text = a.text[:max(0, budget)]
        budget -= len(text)
        if len(text) < len(a.text):
            missing.append(f"Attached file {a.filename} was shortened to fit ({len(text)} of {len(a.text)} characters).")
        sources.append(Source(id=f"{ev.idea_id}.{a.id}", kind="idea_document", label=f"Attached document: {a.filename}",
                              text=text, origin=f"uploaded by {a.uploaded_by or 'the employee'}",
                              status="employee-supplied, unverified", sha256=a.sha256 or _sha(a.text),
                              created_at=_iso(a.created_at)))
    # Company context: the pinned profile and its priorities.
    src = profile_source(profile)
    if profile.get("about") or profile.get("industry"):
        sources.append(Source(id=f"{src}.company", kind="company_context", label=f"Company profile v{profile.get('version')}",
                              text=str(profile.get("about") or ""), origin="company administrator", status="company context"))
    for p in priorities(profile):
        if p.get("id"):
            st = p.get("status") or "stated in profile"
            sources.append(Source(id=f"{src}.{p['id']}", kind="company_priority", label=f"Strategic priority: {p.get('label')}",
                                  text=f"{p.get('label')}: {p.get('detail') or ''}".strip(": "), origin="company administrator",
                                  status=st))
    if not priorities(profile):
        missing.append("The company profile has no strategic priorities, so alignment cannot be judged.")
    # Company evidence: only documents an administrator classified as evidence.
    budget = MAX_COMPANY_EVIDENCE_CHARS
    for a in session.exec(select(Attachment).where(Attachment.purpose == "company", Attachment.evidence_kind == "evidence")
                          .order_by(Attachment.created_at, Attachment.id)).all():
        if not a.text or budget <= 0:
            continue
        text = a.text[:budget]
        budget -= len(text)
        sources.append(Source(id=f"{EVIDENCE_PREFIX}.{a.id}", kind="company_evidence", label=f"Company evidence: {a.filename}",
                              text=text, origin=f"uploaded by {a.uploaded_by or 'an administrator'}",
                              status=a.validation_status or "unverified", sha256=a.sha256 or _sha(a.text),
                              created_at=_iso(a.created_at)))
    # Validation evidence recorded by authorised people, up to the time this run was requested.
    q = select(ProblemValidation).where(ProblemValidation.idea_id == ev.idea_id).order_by(ProblemValidation.id)
    for v in session.exec(q).all():
        if ev.created_at and v.created_at and v.created_at.replace(tzinfo=None) > ev.created_at.replace(tzinfo=None):
            continue
        sources.append(Source(id=f"{VALIDATION_PREFIX}.{v.id}", kind="validation",
                              label=f"Validation by {v.actor_name} ({v.source})", text=v.note,
                              origin=f"{v.actor_name}, {v.actor_role or v.source}", status=v.status,
                              created_at=_iso(v.created_at), origin_kind="idea"))
    sources += problem_sources(session, ev)
    return AssessmentContext(
        tenant_id=ev.tenant_id, idea_id=ev.idea_id, revision=ev.revision, revision_id=revision_id,
        prompt_version=PROMPT_VERSION, rubric_version=rv["version"], rubric=tuple(copy.deepcopy(rv["criteria"])),
        profile=copy.deepcopy(profile), departments=tuple(idea_departments(session)), idea=idea,
        sources=tuple(sources), missing=tuple(missing))


def _before(dt, ev: Evaluation) -> bool:
    return not (ev.created_at and dt and dt.replace(tzinfo=None) > ev.created_at.replace(tzinfo=None))


def problem_sources(session: Session, ev: Evaluation) -> list[Source]:
    """The problem statements linked to the idea when the run was requested, their filer evidence, evidence files
    and validation records. Filer evidence stays "supplied by the filer, not verified" unless the problem has been
    validated by an authorised person."""
    from ..models import IdeaProblem, ProblemStatement
    out: list[Source] = []
    links = session.exec(select(IdeaProblem).where(IdeaProblem.idea_id == ev.idea_id).order_by(IdeaProblem.id)).all()
    budget = MAX_PROBLEM_DOC_CHARS
    for ln in links:
        if not _before(ln.created_at, ev):
            continue
        p = session.get(ProblemStatement, ln.problem_id)
        if not p:
            continue
        vals = [v for v in session.exec(select(ProblemValidation).where(ProblemValidation.problem_id == p.id)
                                        .order_by(ProblemValidation.id)).all() if _before(v.created_at, ev)]
        status = vals[-1].status if vals else "not_validated"
        validated = status in ("validated", "partially_validated")
        ok = "filed with evidence; validated by an authorised person" if validated else \
            "supplied by the filer, not verified"
        tag = f"problem:{p.id}"
        text = "\n".join(x for x in (
            f"Title: {p.title}", f"What hurts: {p.statement}",
            f"Who is affected: {p.affected}" if p.affected else "", f"How often: {p.frequency}" if p.frequency else "",
            f"Impact today: {p.impact}" if p.impact else "",
            f"Colleagues who said they have this problem too: {len(p.supporters or [])}" if p.supporters else "",
            f"Problem validation status: {status.replace('_', ' ')}") if x)
        out.append(Source(id=f"{PROBLEM_PREFIX}.{p.id}", kind="problem_statement",
                          label=f"Problem statement {p.id}: {p.title}", text=text,
                          origin=f"filed by {p.submitter} ({p.department})", status=status, sha256=_sha(text),
                          created_at=_iso(p.created_at), origin_kind=tag))
        out.append(Source(id=f"{PROBLEM_PREFIX}.{p.id}.evidence", kind="problem_evidence",
                          label=f"Evidence filed with problem {p.id}", text=p.evidence,
                          origin=f"filed by {p.submitter}", status=ok, sha256=_sha(p.evidence),
                          created_at=_iso(p.created_at), origin_kind=tag))
        for a in session.exec(select(Attachment).where(Attachment.problem_id == p.id)
                              .order_by(Attachment.created_at, Attachment.id)).all():
            if not a.text or budget <= 0 or not _before(a.created_at, ev):
                continue
            t = a.text[:budget]
            budget -= len(t)
            out.append(Source(id=f"{PROBLEM_PREFIX}.{p.id}.{a.id}", kind="problem_evidence",
                              label=f"Evidence file for problem {p.id}: {a.filename}", text=t,
                              origin=f"uploaded by {a.uploaded_by or 'the filer'}", status=ok,
                              sha256=a.sha256 or _sha(a.text), created_at=_iso(a.created_at), origin_kind=tag))
        for v in vals:
            out.append(Source(id=f"{VALIDATION_PREFIX}.{v.id}", kind="validation",
                              label=f"Validation of problem {p.id} by {v.actor_name} ({v.source})", text=v.note,
                              origin=f"{v.actor_name}, {v.actor_role or v.source}", status=v.status,
                              created_at=_iso(v.created_at), origin_kind=tag))
    return out


def is_profile_ref(ref: str) -> bool:
    return ref.startswith(f"{PROFILE_SOURCE}-v")
