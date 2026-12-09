"""Innovation programmes, panel decisions, eligibility checks, contributors and reward milestones (P0).

Authority: administrators configure programmes; named panel members decide validity and rewards; contributors
sit out of decisions on their own innovation; the AI never decides, never awards and never verifies.
"""
from __future__ import annotations

import copy
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from .. import programme as prog
from ..audit import audit
from ..auth import Actor, can_view, current_user, granted_ids, is_submitter, require
from ..config import MATURITY_STAGES, PATHWAYS, STAGE_LABELS
from ..db import get_session
from ..innovation import panel_or_403, record_stage
from ..models import (Evaluation, Idea, InnovationContributor, InnovationReward, PanelDecision, RewardAllocation, Role,
                      Status, User, utcnow)
from ..schemas import (ContributorIn, EligibilityIn, FulfilIn, PanelDecisionIn, ProgrammeFromTemplate, ProgrammeIn,
                       RewardIn)

router = APIRouter(prefix="/api")


def _on() -> None:
    if not prog.enabled():
        raise HTTPException(404, "Innovation programmes are switched off")


def _public(p) -> dict:
    return {"key": p.key, "version": p.version, "name": p.name, "status": p.status, "open": prog.is_open(p),
            "config": p.config, "note": p.note, "created_by": p.created_by, "created_at": p.created_at,
            "rubric_version": prog.rubric_id(p)}


# ------------------------------------------------------------------ configuration

@router.get("/programmes")
def list_programmes(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """This company's programmes (newest versions), the stages and pathways, and the templates an admin can start from."""
    return {"enabled": prog.enabled(), "programmes": [_public(p) for p in prog.programmes(session)],
            "stages": MATURITY_STAGES, "pathways": PATHWAYS,
            "outcomes": {k: v["label"] for k, v in prog.OUTCOMES.items()},
            "templates": [{"key": k, "name": t["name"], "source": t["source"]} for k, t in prog.TEMPLATES.items()]
            if user.has(Role.ADM) and prog.enabled() else []}


@router.get("/programmes/{key}/versions")
def programme_versions(key: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    _on()
    rows = prog.all_rows(session, key)
    if not rows:
        raise HTTPException(404, "Programme not found")
    return [_public(p) for p in reversed(rows)]


@router.get("/programmes/templates/{name}")
def template(name: str, user: Actor = Depends(current_user)):
    _on()
    require(user, Role.ADM, action="configure programmes")
    t = prog.TEMPLATES.get(name)
    if not t:
        raise HTTPException(404, "Template not found")
    return copy.deepcopy(t)


@router.post("/programmes", status_code=201)
def create_programme(body: ProgrammeIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    _on()
    require(user, Role.ADM, action="configure programmes")
    try:
        p = prog.save(session, body.config, user.name, status=body.status, note=body.note)
    except prog.ProgrammeError as e:
        raise HTTPException(422, str(e))
    if p.version != 1:
        raise HTTPException(409, f"A programme called {p.name} already exists; edit it instead")
    audit(session, "programme", user.name, actor_id=user.id, note=f"Created programme {p.name} v1 ({p.status}).")
    session.commit()
    return _public(p)


@router.post("/programmes/from-template", status_code=201)
def create_from_template(body: ProgrammeFromTemplate, user: Actor = Depends(current_user),
                         session: Session = Depends(get_session)):
    """Start this company's programme from a template, e.g. the AdTech Innovation League rulebook. The copy is the
    company's own data from then on; undisclosed reward amounts stay empty and the SLA stays unconfirmed."""
    _on()
    require(user, Role.ADM, action="configure programmes")
    t = prog.TEMPLATES.get(body.template)
    if not t:
        raise HTTPException(404, "Template not found")
    cfg = copy.deepcopy(t)
    cfg["panel_member_ids"] = body.panel_member_ids
    if prog.latest(session, prog._slug(cfg["name"])):
        raise HTTPException(409, f"{cfg['name']} already exists; edit it instead")
    try:
        p = prog.save(session, cfg, user.name, status=body.status, note=f"From template: {t['source']}")
    except prog.ProgrammeError as e:
        raise HTTPException(422, str(e))
    audit(session, "programme", user.name, actor_id=user.id,
          note=f"Created programme {p.name} v1 from the {t['source']} template. Decision SLA "
               f"{p.config['sla']['working_days']} working days, NOT CONFIRMED: {p.config['sla']['note']}")
    session.commit()
    return _public(p)


@router.put("/programmes/{key}")
def update_programme(key: str, body: ProgrammeIn, user: Actor = Depends(current_user),
                     session: Session = Depends(get_session)):
    """Every save is a new version. Ideas, decisions and rewards keep the version they were made under."""
    _on()
    require(user, Role.ADM, action="configure programmes")
    prev = prog.latest(session, key)
    if not prev:
        raise HTTPException(404, "Programme not found")
    try:
        p = prog.save(session, body.config, user.name, key=key, status=body.status, note=body.note)
    except prog.ProgrammeError as e:
        raise HTTPException(422, str(e))
    changed = sorted(k for k in set(prev.config) | set(p.config) if prev.config.get(k) != p.config.get(k))
    audit(session, "programme", user.name, actor_id=user.id,
          note=f"Programme {p.name} v{prev.version} -> v{p.version} ({p.status}). Changed: {', '.join(changed) or 'nothing'}."
               + (f" Note: {body.note}" if body.note else ""))
    session.commit()
    return _public(p)


# ------------------------------------------------------------------ views

def innovation_view(session: Session, idea: Idea, user: Actor, ev: Optional[Evaluation]) -> dict:
    """Everything about the innovation layer of one idea, as the idea page shows it."""
    p = prog.for_idea(session, idea)
    team = prog.contributors(session, idea.id)
    view = {
        "maturity_stage": idea.maturity_stage, "stage_label": STAGE_LABELS.get(idea.maturity_stage or 0),
        "pathway": idea.pathway, "pathway_label": PATHWAYS.get(idea.pathway or ""),
        "categories": idea.categories or [],
        "contributors": [c.model_dump() for c in team],
        "can_edit_team": is_submitter(user, idea) and idea.status not in (Status.REJECTED, Status.WITHDRAWN, Status.CLOSED),
        "programme": None,
    }
    if not p:
        return view
    cfg = p.config or {}
    panel = prog.panel_ids(p)
    member = user.id in panel
    conflicted = member and prog.is_contributor(session, idea, user.id)
    people = {u.id: u.name for u in session.exec(select(User).where(User.id.in_(panel))).all()} if panel else {}
    decs = prog.decisions(session, idea.id)
    view["programme"] = {
        "key": p.key, "version": p.version, "name": p.name, "rubric": cfg.get("rubric") or [],
        "rubric_version": prog.rubric_id(p), "threshold": prog.threshold(p),
        "validity_definition": cfg.get("validity_definition"),
        "categories": cfg.get("categories") or [], "rewards": cfg.get("rewards") or [],
        "rewards_note": cfg.get("rewards_note"), "rules": cfg.get("rules") or {},
        "panel": [{"id": i, "name": people.get(i, i)} for i in panel],
        "status": idea.programme_status, "status_label": prog.OUTCOMES.get(idea.programme_status or "", {}).get("label")
        or ("Waiting for the panel" if idea.programme_status == "submitted" else None),
        "eligibility": idea.eligibility or {},
        "ai": prog.ai_eligibility(p, ev),
        "sla": prog.sla_view(session, idea, p),
        "decisions": [d.model_dump() for d in decs],
        "valid": prog.has_valid(session, idea.id),
        "rewards_awarded": prog.rewards(session, idea.id),
        "is_panel": member, "conflicted": conflicted, "can_decide": member and not conflicted,
    }
    return view


def _idea(session: Session, idea_id: str, user: Actor) -> Idea:
    idea = session.get(Idea, idea_id)
    if not idea or not can_view(session, user, idea):
        raise HTTPException(404, f"{idea_id} not found")
    return idea


@router.get("/programme/queue")
def panel_queue(user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Programme submissions for the panel: SLA, AI suggestion, programme status, eligibility flags."""
    _on()
    mine = [p for p in prog.programmes(session) if prog.is_panel(p, user.id)]
    if not mine and not user.has(Role.LDR, Role.ADM):
        raise HTTPException(403, "The panel queue is for programme panel members")
    keys = {p.key for p in mine} or {p.key for p in prog.programmes(session)}
    granted = granted_ids(session, user)
    rows = session.exec(select(Idea).where(Idea.programme_key.in_(keys)).order_by(Idea.created_at)).all()
    out = []
    for i in rows:
        if not can_view(session, user, i, granted):
            continue
        p = prog.for_idea(session, i)
        ev = session.exec(select(Evaluation).where(Evaluation.idea_id == i.id).order_by(Evaluation.id.desc())).first()
        elig = i.eligibility or {}
        out.append({
            "id": i.id, "title": i.title, "department": i.department, "submitter": i.submitter, "status": i.status,
            "created_at": i.created_at, "maturity_stage": i.maturity_stage, "pathway": i.pathway,
            "categories": i.categories or [], "programme": p.name if p else i.programme_key,
            "programme_status": i.programme_status,
            "programme_status_label": prog.OUTCOMES.get(i.programme_status or "", {}).get("label") or "Waiting for the panel",
            "ai": prog.ai_eligibility(p, ev) if p else None, "sla": prog.sla_view(session, i, p),
            "customer_approval": (elig.get("customer") or {}).get("status") if (elig.get("customer") or {}).get("required") else None,
            "backlog": (elig.get("backlog") or {}).get("status"), "duplicate": (elig.get("duplicate") or {}).get("status"),
            "conflicted": prog.is_contributor(session, i, user.id),
            "rewards": len(session.exec(select(InnovationReward.id).where(InnovationReward.idea_id == i.id,
                                                                          InnovationReward.status != "declined")).all()),
        })
    return {"items": out, "programmes": [{"key": p.key, "name": p.name, "version": p.version} for p in mine]}


# ------------------------------------------------------------------ contributors

@router.post("/ideas/{idea_id}/contributors", status_code=201)
def add_contributor(idea_id: str, body: ContributorIn, user: Actor = Depends(current_user),
                    session: Session = Depends(get_session)):
    idea = _idea(session, idea_id, user)
    if not is_submitter(user, idea):
        raise HTTPException(403, "Only the submitter can change the team")
    u = session.get(User, body.user_id)
    if not u or not u.is_active:
        raise HTTPException(422, "Unknown colleague")
    if any(c.user_id == u.id for c in prog.contributors(session, idea_id)):
        raise HTTPException(409, f"{u.name} is already on the team")
    c = InnovationContributor(idea_id=idea_id, user_id=u.id, name=u.name, role="contributor",
                              contribution=body.contribution, added_by=user.name)
    session.add(c)
    audit(session, "contributor", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"Added {u.name} to the team." + (f" Contribution: {body.contribution}" if body.contribution else ""))
    session.commit()
    session.refresh(c)
    return c


@router.delete("/ideas/{idea_id}/contributors/{contributor_id}")
def remove_contributor(idea_id: str, contributor_id: int, user: Actor = Depends(current_user),
                       session: Session = Depends(get_session)):
    """Soft removal: the record stays for history; rewards already allocated are not changed."""
    idea = _idea(session, idea_id, user)
    if not is_submitter(user, idea):
        raise HTTPException(403, "Only the submitter can change the team")
    c = session.get(InnovationContributor, contributor_id)
    if not c or c.idea_id != idea_id or c.removed_at:
        raise HTTPException(404, "Contributor not found")
    if c.role == "lead":
        raise HTTPException(409, "The lead submitter stays on the team")
    c.removed_at, c.removed_by = utcnow(), user.name
    session.add(c)
    audit(session, "contributor", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"Removed {c.name} from the team (rewards already allocated are unchanged).")
    session.commit()
    return {"ok": True}


# ------------------------------------------------------------------ eligibility checks

@router.post("/ideas/{idea_id}/eligibility")
def record_eligibility(idea_id: str, body: EligibilityIn, user: Actor = Depends(current_user),
                       session: Session = Depends(get_session)):
    """Backlog check (new ideas only), duplicate check (first in wins) and customer approval, recorded by a panel member.
    Nothing is merged automatically; a duplicate is referred to the earliest submission."""
    _on()
    idea = _idea(session, idea_id, user)
    p = panel_or_403(session, idea, user, "record eligibility checks")
    elig = dict(idea.eligibility or {})
    rec = {"note": body.note, "by": user.name, "by_id": user.id, "at": utcnow().isoformat(),
           "programme_version": p.version}
    if body.check == "backlog":
        if body.status not in ("clear", "in_backlog"):
            raise HTTPException(422, "Backlog status must be clear or in_backlog")
        rec.update(status=body.status, reference=body.reference)
        summary = ("Not in the backlog or existing plans." if body.status == "clear"
                   else f"Already planned or in the backlog{(' (' + body.reference + ')') if body.reference else ''}.")
    elif body.check == "duplicate":
        if body.status == "none":
            rec.update(status="none")
            summary = "No earlier duplicate found."
        elif body.status == "duplicate_of":
            other = session.get(Idea, body.other_idea_id or "")
            if not other or other.id == idea.id or not can_view(session, user, other):
                raise HTTPException(422, "Name the other idea this duplicates")
            mine, theirs = idea.created_at, other.created_at
            if theirs.replace(tzinfo=None) <= mine.replace(tzinfo=None):
                rec.update(status="later_duplicate", earliest_id=other.id, earliest_at=theirs.isoformat())
                summary = f"Duplicate of {other.id}, which was submitted first: the earlier submission wins."
            else:
                rec.update(status="earliest", later_ids=[other.id])
                summary = f"{other.id} duplicates this idea, but this one was submitted first, so it keeps its place."
                o = dict(other.eligibility or {})
                o["duplicate"] = {"status": "later_duplicate", "earliest_id": idea.id, "earliest_at": mine.isoformat(),
                                  "note": body.note, "by": user.name, "by_id": user.id, "at": rec["at"]}
                other.eligibility = o
                session.add(other)
                audit(session, "eligibility", user.name, actor_id=user.id, idea_id=other.id, revision=other.revision,
                      note=f"Duplicate check: {idea.id} covers the same idea and was submitted first (first in wins).")
        else:
            raise HTTPException(422, "Duplicate status must be none or duplicate_of")
    else:
        if body.status not in ("not_needed", "pending", "approved", "declined"):
            raise HTTPException(422, "Customer approval status must be not_needed, pending, approved or declined")
        rec.update(status=body.status, required=body.status != "not_needed",
                   customers=body.customers or (elig.get("customer") or {}).get("customers") or [])
        summary = {"not_needed": "No customer system involved: customer approval not needed.",
                   "pending": "Customer approval needed before a POC; not yet obtained.",
                   "approved": "Customer approval recorded (by an authorised person).",
                   "declined": "The customer declined."}[body.status]
    elig[body.check] = rec
    idea.eligibility, idea.updated_at = elig, utcnow()
    session.add(idea)
    audit(session, "eligibility", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"{body.check.capitalize()} check: {summary} {body.note}")
    session.commit()
    return {"eligibility": elig}


# ------------------------------------------------------------------ panel decisions

@router.post("/ideas/{idea_id}/panel-decision", status_code=201)
def panel_decision(idea_id: str, body: PanelDecisionIn, user: Actor = Depends(current_user),
                   session: Session = Depends(get_session)):
    """A panel decision. The panel's own ratings give the score (computed here); 'Valid' needs a complete rating
    set at or above the programme threshold plus the backlog and duplicate checks. The AI score is recorded for
    reference only."""
    _on()
    idea = _idea(session, idea_id, user)
    p = panel_or_403(session, idea, user, "panel decisions")
    if body.outcome not in prog.OUTCOMES:
        raise HTTPException(422, f"Unknown outcome {body.outcome}")
    if idea.status in (Status.WITHDRAWN, Status.CLOSED):
        raise HTTPException(409, f"{idea.id} is {idea.status}")
    try:
        score, missing = prog.panel_score(p, body.ratings)
    except prog.ProgrammeError as e:
        raise HTTPException(422, str(e))
    if not body.ratings:
        score, missing = None, [c["key"] for c in prog.rubric(p)]
    blockers = prog.decision_blockers(session, idea, p, body.outcome, score, missing)
    if blockers:
        raise HTTPException(409, "Not yet: " + " ".join(blockers))
    ev = session.exec(select(Evaluation).where(Evaluation.idea_id == idea_id).order_by(Evaluation.id.desc())).first()
    d = PanelDecision(idea_id=idea_id, revision=idea.revision, outcome=body.outcome, reason=body.reason.strip(),
                      actor_id=user.id, actor_name=user.name, programme_key=p.key, programme_version=p.version,
                      ratings=body.ratings or None, panel_score=score, threshold=prog.threshold(p),
                      evaluation_id=ev.id if ev else None, ai_score=ev.weighted_score if ev else None,
                      eligibility=copy.deepcopy(idea.eligibility or {}), evidence=body.evidence,
                      conflict_note=body.conflict_note)
    session.add(d)
    old_status = idea.status
    idea.programme_status, idea.updated_at = body.outcome, utcnow()
    to = prog.OUTCOMES[body.outcome]["status"]
    moved = ""
    if to and idea.status in Status.PRE_APPROVAL and idea.status != to:
        idea.status = to
        moved = f" Idea status {old_status} -> {to}."
    if body.outcome in prog.STAGE_FLOOR:
        record_stage(session, idea, prog.STAGE_FLOOR[body.outcome], user, f"Confirmed by the {p.name} panel.")
    session.add(idea)
    label = prog.OUTCOMES[body.outcome]["label"]
    score_txt = f" Panel score {score:g}/100 (threshold {prog.threshold(p):g})." if score is not None else ""
    ai_txt = f" AI suggestion {ev.weighted_score:g} (reference only)." if ev and ev.weighted_score is not None else ""
    audit(session, "panel_decision", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          from_status=old_status if moved else None, to_status=idea.status if moved else None,
          note=f"{p.name} panel: {label}.{score_txt}{ai_txt}{moved} Reason: {body.reason.strip()} "
               f"[programme v{p.version}, r{idea.revision}]")
    session.commit()
    session.refresh(d)
    return d


# ------------------------------------------------------------------ rewards

@router.post("/ideas/{idea_id}/rewards", status_code=201)
def decide_reward(idea_id: str, body: RewardIn, user: Actor = Depends(current_user),
                  session: Session = Depends(get_session)):
    """A panel member approves (or declines) one reward milestone. Rewards stack by stage; each milestone is
    awarded at most once per innovation. Amounts come only from the programme configuration (undisclosed = empty).
    The equal team split, the panel-member exclusion and the monthly limits are applied here."""
    _on()
    idea = _idea(session, idea_id, user)
    p = panel_or_403(session, idea, user, "reward decisions")
    rule = prog.reward_rule(p, body.milestone)
    if not rule:
        raise HTTPException(422, f"{p.name} has no reward milestone {body.milestone}")
    existing = session.exec(select(InnovationReward).where(InnovationReward.idea_id == idea_id,
                                                           InnovationReward.milestone == body.milestone,
                                                           InnovationReward.status != "declined")).first()
    if existing:
        raise HTTPException(409, f"{rule['label']} was already awarded for this innovation")
    if body.decision == "approve":
        need = rule.get("requires") or "valid"
        ok = prog.has_valid(session, idea_id) if need == "valid" else (
            prog.has_valid(session, idea_id) and any(d.outcome == need for d in prog.decisions(session, idea_id)))
        if not ok:
            raise HTTPException(409, f"Not yet: {rule['stage'] or rule['label']} needs the panel decision "
                                     f"'{prog.OUTCOMES[need]['label']}' first.")
        if not (p.config or {}).get("rewards_stack", True):
            other = session.exec(select(InnovationReward).where(InnovationReward.idea_id == idea_id,
                                                                InnovationReward.status != "declined")).first()
            if other:
                raise HTTPException(409, f"{p.name} rewards do not stack; {other.reward_label} was already awarded")
    last = session.exec(select(PanelDecision).where(PanelDecision.idea_id == idea_id)
                        .order_by(PanelDecision.id.desc())).first()
    r = InnovationReward(idea_id=idea_id, milestone=body.milestone, programme_key=p.key, programme_version=p.version,
                         rule=copy.deepcopy(rule), reward_label=rule["label"], amount_inr=rule.get("amount_inr"),
                         status="approved" if body.decision == "approve" else "declined", reason=body.reason.strip(),
                         decided_by=user.id, decided_by_name=user.name, panel_decision_id=last.id if last else None)
    session.add(r)
    session.flush()
    allocs = prog.plan_allocations(session, idea, p, rule) if body.decision == "approve" else []
    for a in allocs:
        session.add(RewardAllocation(reward_id=r.id, idea_id=idea_id, milestone=body.milestone, **a))
    amount = f"INR {rule['amount_inr']:,.0f}" if rule.get("amount_inr") is not None else "amount not yet disclosed"
    split = "; ".join(f"{a['name']}: " + (f"{a['share'] * 100:g}%" if a["status"] == "allocated"
                                           else f"excluded ({a['excluded_reason']})") for a in allocs)
    audit(session, "reward", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"{p.name} panel {'approved' if body.decision == 'approve' else 'declined'} {rule['label']} "
               f"({rule.get('stage')}, {amount}). {('Allocation: ' + split + '.') if split else ''} "
               f"Reason: {body.reason.strip()} [programme v{p.version}]")
    session.commit()
    return next(x for x in prog.rewards(session, idea_id) if x["id"] == r.id)


@router.post("/rewards/{reward_id}/fulfil")
def fulfil_reward(reward_id: int, body: FulfilIn, user: Actor = Depends(current_user),
                  session: Session = Depends(get_session)):
    """Record the voucher or payment reference once the reward has been handed over."""
    _on()
    r = session.get(InnovationReward, reward_id)
    if not r:
        raise HTTPException(404, "Reward not found")
    idea = _idea(session, r.idea_id, user)
    p = prog.get_version(session, r.programme_key, r.programme_version)
    if not (prog.is_panel(prog.latest(session, r.programme_key), user.id) or user.has(Role.ADM)) or \
            prog.is_contributor(session, idea, user.id):
        raise HTTPException(403, "Only a panel member or administrator who is not on the team can record fulfilment")
    if r.status != "approved":
        raise HTTPException(409, f"This reward is {r.status}")
    r.status, r.fulfilment_ref, r.fulfilled_at, r.fulfilled_by = "fulfilled", body.reference, utcnow(), user.name
    session.add(r)
    audit(session, "reward", user.name, actor_id=user.id, idea_id=r.idea_id, revision=idea.revision,
          note=f"{r.reward_label} fulfilled (reference {body.reference}){' under ' + p.name if p else ''}.")
    session.commit()
    return next(x for x in prog.rewards(session, r.idea_id) if x["id"] == r.id)
