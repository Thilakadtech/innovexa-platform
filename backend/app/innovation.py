"""Stage-aware submission (Innovation-to-Impact P0): maturity stage, pathway, programme, categories, contributors.

Both pathways create the same Idea record (one lifecycle, one analytics base): Pathway A (new idea journey,
stages 1-3) and Pathway B (fast track for an existing POC, pilot or implemented solution, stages 4-6). Stage 7
(impact verified) is never claimed at submission. The stage is the employee's statement; reaching a stage does
not prove that something works or creates value.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session

from . import programme as prog
from .audit import audit
from .auth import Actor, grant
from .config import STAGE_LABELS, pathway_for
from .models import Idea, InnovationContributor, InnovationProgramme, User, utcnow
from .schemas import IdeaIn


def choose_programme(session: Session, user: Actor, body: IdeaIn, department: str) -> Optional[InnovationProgramme]:
    open_ = prog.open_programmes(session)
    if body.programme_key:
        p = next((x for x in open_ if x.key == body.programme_key), None)
        if not p:
            raise HTTPException(422, f"Programme {body.programme_key} is not open for submissions")
    elif len(open_) == 1:
        p = open_[0]
    else:
        return None  # no programme, or several and none chosen: a standard idea
    elig = (p.config or {}).get("eligible_departments") or []
    if elig and department not in elig and user.department not in elig:
        if body.programme_key:
            raise HTTPException(422, f"{p.name} is open to {', '.join(elig)} only")
        return None
    return p


def check_submission(p: Optional[InnovationProgramme], body: IdeaIn, fields: dict) -> dict:
    """Programme rules at submission. Returns the initial eligibility record."""
    if not p:
        return {}
    rules = (p.config or {}).get("rules") or {}
    if rules.get("confidentiality_ack_required") and not body.confidentiality_ack:
        raise HTTPException(422, "Confirm that the submission contains no customer data, patient information, "
                                 "credentials or screenshots of production systems.")
    text = " ".join([fields["title"], fields["description"], fields["expected_impact"],
                     *[str(v) for v in (fields.get("details") or {}).values() if isinstance(v, str)]])
    if prog.credential_hits(text):
        raise HTTPException(422, "The submission looks like it contains a password, key or token. Remove it and "
                                 "describe the problem instead (share the idea, never the data).")
    cats = {c["key"] for c in (p.config or {}).get("categories") or []}
    bad = [c for c in body.categories if c not in cats]
    if bad:
        raise HTTPException(422, f"Unknown category: {', '.join(bad)}")
    if len(body.categories) > 1 and not (p.config or {}).get("multiple_categories", True):
        raise HTTPException(422, "Choose one category")
    stage = body.maturity_stage
    if stage and pathway_for(stage) not in (p.config or {}).get("pathways", ["new_idea", "fast_track"]):
        raise HTTPException(422, f"{p.name} does not accept this pathway")
    elig: dict = {}
    if rules.get("customer_approval_required"):
        named = prog.mentions_customers(p, text)
        if named or body.touches_customer_systems:
            elig["customer"] = {
                "required": True, "customers": named, "status": "pending",
                "note": ("Mentions " + ", ".join(named) if named else "The employee says it touches customer systems")
                        + ": the customer must be consulted and approve before any POC starts.",
                "by": "Innovexa (automatic flag)", "at": utcnow().isoformat()}
    return elig


def stage_meta(body: IdeaIn, p: Optional[InnovationProgramme]) -> dict:
    """Structured keys stored on the idea and in the revision snapshot."""
    out: dict = {}
    if body.maturity_stage:
        out["maturity_stage"] = body.maturity_stage
        out["pathway"] = pathway_for(body.maturity_stage)
    if p and body.categories:
        out["categories"] = list(dict.fromkeys(body.categories))
    return out


def add_contributors(session: Session, idea: Idea, submitter: Actor, ids: list[str]) -> list[str]:
    """Lead = the submitter; named colleagues from the same company join as contributors."""
    session.add(InnovationContributor(idea_id=idea.id, user_id=submitter.id, name=submitter.name, role="lead",
                                      added_by=submitter.name))
    names = []
    for uid in dict.fromkeys(ids):
        if uid == submitter.id:
            continue
        u = session.get(User, uid)  # tenant-filtered: another company's user is simply not found
        if not u or not u.is_active:
            raise HTTPException(422, f"Unknown colleague {uid}")
        session.add(InnovationContributor(idea_id=idea.id, user_id=u.id, name=u.name, role="contributor",
                                          added_by=submitter.name))
        names.append(u.name)
    return names


def after_submit(session: Session, idea: Idea, user: Actor, p: Optional[InnovationProgramme], team: list[str]) -> str:
    """Panel access for sensitive programme ideas and the audit note. Returns extra note text."""
    bits = []
    if idea.maturity_stage:
        bits.append(f"Stage {idea.maturity_stage} ({STAGE_LABELS[idea.maturity_stage]}), "
                    + ("fast track for existing work." if idea.pathway == "fast_track" else "new idea journey."))
    if p:
        bits.append(f"Entered into {p.name} v{p.version}.")
        if idea.visibility == "sensitive":
            for uid in prog.panel_ids(p):
                if uid != user.id:
                    grant(session, idea.id, uid, f"{p.name} panel")
        if (idea.eligibility or {}).get("customer", {}).get("required"):
            bits.append("Customer approval needed before any POC.")
    if team:
        bits.append("Team: " + ", ".join([user.name] + team) + ".")
    return " ".join(bits)


def panel_or_403(session: Session, idea: Idea, user: Actor, action: str) -> InnovationProgramme:
    p = prog.for_idea(session, idea)
    if not p:
        raise HTTPException(409, f"{idea.id} is not part of an innovation programme")
    if not prog.is_panel(p, user.id):
        raise HTTPException(403, f"Only {p.name} panel members can {action}")
    if prog.is_contributor(session, idea, user.id):
        raise HTTPException(403, f"You are on this innovation's team, so you sit out of {action} (conflict of interest)")
    return p


def record_stage(session: Session, idea: Idea, stage: int, actor: Actor, why: str) -> None:
    if stage and (idea.maturity_stage or 0) < stage:
        old = idea.maturity_stage
        idea.maturity_stage = stage
        idea.pathway = idea.pathway or pathway_for(stage)
        audit(session, "maturity", actor.name, actor_id=actor.id, idea_id=idea.id, revision=idea.revision,
              note=f"Maturity {('stage ' + str(old)) if old else 'not stated'} -> stage {stage} "
                   f"({STAGE_LABELS[stage]}). {why}")
