from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlmodel import Session, select

from ..audit import audit
from ..auth import Actor, can_view, current_user, grant, granted_ids, is_line_manager, is_submitter, require
from ..departments import idea_departments
from ..config import GROWTH_TYPES, LLM_PROVIDER, TRIAGE_USER_IDS
from ..db import engine, get_session
from ..evaluation.providers import ProviderError, resolve
from ..evaluation.evidence import resolve_for_evaluation
from ..evaluation.service import create_pending, run_evaluation
from ..files import attachment_public as file_public
from ..models import (AppSetting, Attachment, Comment, ProblemValidation, Decision, Evaluation, HistoryEvent, Idea, IdeaRevision, ReviewAssignment,
                      Role, Status, User, utcnow)
from ..policy import compute_route, review_readiness
from ..schemas import CommentIn, EvaluateIn, IdeaIn, IdeaRevise, IdeaSummary, RerouteIn, ReviewIn, RoutingIn, TransitionIn
from ..workflow import DECISIONS, REASON_REQUIRED, actions, check, check_code

router = APIRouter(prefix="/api")
SME_DEPARTMENT = {"security": "Security", "financial": "Finance", "technical": "Dev", "operational": "Operations"}
REVISABLE = {Status.SUBMITTED, Status.NEEDS_REVISION}


# ---------- helpers ----------

def next_idea_id(session: Session) -> str:
    # Idea ids are unique across all tenants (primary key), so the counter deliberately looks at every tenant.
    ids = session.exec(select(Idea.id).execution_options(skip_tenant=True)).all()
    nums = [int(m.group(1)) for i in ids if (m := re.match(r"IDEA-(\d+)$", i))]
    return f"IDEA-{(max(nums) + 1 if nums else 1):03d}"


def get_idea(session: Session, idea_id: str, actor: Optional[Actor] = None) -> Idea:
    idea = session.get(Idea, idea_id)
    # A restricted idea answers exactly like a missing one, so nothing leaks.
    if not idea or (actor and not can_view(session, actor, idea)):
        raise HTTPException(404, f"{idea_id} not found")
    return idea


def get_setting(session: Session, key: str) -> Optional[AppSetting]:
    """Per-tenant setting (the tenant filter is applied automatically)."""
    return session.exec(select(AppSetting).where(AppSetting.key == key)).first()


def ai_defaults(session: Session) -> tuple[str, Optional[str]]:
    p = get_setting(session, "llm_provider")
    m = get_setting(session, "llm_model")
    return (p.value if p and p.value else LLM_PROVIDER), (m.value if m and m.value else None)


def latest_eval(session: Session, idea_id: str) -> Optional[Evaluation]:
    return session.exec(
        select(Evaluation).where(Evaluation.idea_id == idea_id).order_by(Evaluation.id.desc())
    ).first()


def schedule_evaluation(session: Session, bg: BackgroundTasks, idea: Idea,
                        provider: Optional[str] = None, model: Optional[str] = None,
                        revision: Optional[int] = None) -> Evaluation:
    """The background job gets only immutable ids; it reloads its own data inside the idea's tenant."""
    if not provider:  # the admin-chosen default provider and model
        provider, default_model = ai_defaults(session)
        model = model or default_model
    ev = create_pending(session, idea, provider, revision)
    bg.add_task(run_evaluation, engine, ev.id, provider, model)
    return ev


def assignments(session: Session, idea_id: str) -> list[ReviewAssignment]:
    return list(session.exec(select(ReviewAssignment).where(ReviewAssignment.idea_id == idea_id)
                             .order_by(ReviewAssignment.id)).all())


def can_review(actor: Actor, idea: Idea, a: ReviewAssignment) -> bool:
    if is_submitter(actor, idea) or idea.status != Status.UNDER_REVIEW:
        return False
    if a.kind == "sme":
        return actor.has(Role.SME) and (a.sme_area in (None, actor.sme_area))
    return actor.has(Role.REV) and actor.department == a.department


def my_action(session: Session, actor: Actor, idea: Idea) -> Optional[str]:
    if is_submitter(actor, idea):
        return "revise" if idea.status == Status.NEEDS_REVISION else None
    manager = is_line_manager(actor, idea)
    if idea.status == Status.SUBMITTED and (manager or (not idea.manager_id and (
            actor.has(Role.REV, Role.LDR) or (actor.has(Role.DEP) and actor.department == idea.department)))):
        return "triage"
    if idea.status == Status.UNDER_REVIEW:
        if any(a.status != "submitted" and can_review(actor, idea, a) for a in assignments(session, idea.id)):
            return "review"
        if manager or check(session, actor, idea, Status.APPROVED)[0]:
            return "decide"
    if idea.status == Status.DECISION_PENDING:
        if check(session, actor, idea, Status.APPROVED)[0]:
            return "decide"
    return None


def summary(session: Session, idea: Idea, actor: Actor) -> IdeaSummary:
    ev = latest_eval(session, idea.id)
    rep = ev.report if ev and ev.report else {}
    route = compute_route(session, idea)["route"] if idea.status in Status.PRE_APPROVAL else None
    return IdeaSummary(
        **idea.model_dump(include=set(IdeaSummary.model_fields) & set(Idea.model_fields)),
        weighted_score=ev.weighted_score if ev else None,
        assessment_complete=ev.complete if ev else None,
        evaluation_status=ev.status if ev else None,
        category=rep.get("category"), clarity=rep.get("clarity"),
        suggested_idea_type=rep.get("idea_type"),
        route=route, my_action=my_action(session, actor, idea),
    )


def derive_title(description: str) -> str:
    """A short title from the first sentence: drop labels like "Problem:" and stop at a clause boundary."""
    text = re.sub(r"^\s*(problem|idea|proposal|summary|title|background)\s*[:\-]\s*", "", description.strip(), flags=re.I)
    first = re.split(r"(?<=[.!?])\s|\n", text, maxsplit=1)[0]
    words = first.split()
    if len(words) > 10:
        words = words[:10]
        # end on a natural break rather than mid-list ("collections, complaints,")
        for n in range(len(words) - 1, 4, -1):
            if words[n - 1].endswith((",", ";", ":")):
                words = words[:n]
                break
    t = " ".join(words).rstrip(" ,;:.-")
    return (t[:1].upper() + t[1:])[:150] or "Untitled idea"


def clean_details(body: IdeaIn) -> Optional[dict]:
    d = {k: v.strip() for k, v in (body.details.model_dump() if body.details else {}).items() if v and v.strip()}
    return d or None


def grant_routed(session: Session, idea: Idea, route: dict) -> None:
    """Sensitive ideas: authorise exactly the people the routing involves."""
    if idea.visibility != "sensitive":
        return
    for u in session.exec(select(User)).all():
        roles = set(u.roles or [])
        depts = idea.participating_departments or []
        who = ((Role.REV in roles and u.department in depts)
               or (Role.SME in roles and any(a.kind == "sme" and a.sme_area == u.sme_area
                                             for a in assignments(session, idea.id)))
               or (Role.LDR in roles and route.get("route") == "leadership")
               or (Role.DEP in roles and u.department == route.get("approver_department")))
        if who:
            grant(session, idea.id, u.id, "routed reviewer/approver")


# ---------- ideas ----------

@router.post("/ideas", status_code=201)
def submit_idea(body: IdeaIn, bg: BackgroundTasks, user: Actor = Depends(current_user),
                session: Session = Depends(get_session)):
    require(user, Role.EMP, action="submit ideas")
    from ..config import problem_first_required
    from .problems import check_linkable
    if problem_first_required() and not body.problem_ids:
        raise HTTPException(422, "Start from a problem: link this idea to at least one problem statement "
                                 "(file a new one if it isn't there yet)")
    problems = check_linkable(session, user, body.problem_ids)
    allowed = idea_departments(session)
    department = (body.department or "").strip() or (user.department if user.department in allowed else "Other")
    if department not in allowed:
        raise HTTPException(422, f"Unknown department {department}")
    fields = dict(title=(body.title or "").strip() or derive_title(body.description), department=department,
                  description=body.description.strip(), expected_impact=(body.expected_impact or "").strip(),
                  details=clean_details(body), idea_type=body.idea_type)
    from ..innovation import add_contributors, after_submit, check_submission, choose_programme, stage_meta
    programme = choose_programme(session, user, body, department)
    eligibility = check_submission(programme, body, fields)
    meta = stage_meta(body, programme)
    if meta:  # kept in the revision snapshot too, so an assessment of this revision sees its own stage
        fields["details"] = {**(fields["details"] or {}), **meta}
    me = session.get(User, user.id)
    boss = session.get(User, me.manager_id) if me and me.manager_id else None
    manager_id = boss.id if boss and boss.is_active and boss.id != user.id else None
    idea = Idea(id=next_idea_id(session), submitter=user.name, submitter_id=user.id,
                visibility=body.visibility, manager_id=manager_id, **fields,
                maturity_stage=meta.get("maturity_stage"), pathway=meta.get("pathway"), categories=meta.get("categories"),
                programme_key=programme.key if programme else None,
                programme_version=programme.version if programme else None,
                programme_status="submitted" if programme else None, eligibility=eligibility or None)
    session.add(idea)
    session.add(IdeaRevision(idea_id=idea.id, revision=1, author=user.name, **fields))
    from ..problems import link as link_problem
    for p in problems:
        link_problem(session, user, idea.id, p.id)
    team = add_contributors(session, idea, user, body.contributor_ids)
    if body.attachment_ids:
        from .files import link_to_idea
        link_to_idea(session, user, idea.id, body.attachment_ids)
    notes = [f"Sent to {boss.name} (reporting manager)." if manager_id else
             "No reporting manager set: any reviewer can pick it up."]
    if problems:
        notes.append("Addresses problem statement(s) " + ", ".join(p.id for p in problems) + ".")
    if body.visibility == "sensitive":
        notes.append("Sensitive: visible to the contributor and authorised reviewers only.")
    extra = after_submit(session, idea, user, programme, team)
    if extra:
        notes.append(extra)
    audit(session, "submitted", user.name, actor_id=user.id, idea_id=idea.id, revision=1, to_status=Status.SUBMITTED,
          note=" ".join(notes))
    if manager_id and body.visibility == "sensitive":
        grant(session, idea.id, manager_id, "reporting manager")
    if body.visibility == "sensitive" and not manager_id:
        for uid in triage_reviewers(session, user):
            grant(session, idea.id, uid, "triage reviewer")
    session.commit()
    session.refresh(idea)
    schedule_evaluation(session, bg, idea)
    return detail(idea.id, user, session)


def triage_reviewers(session: Session, submitter: Actor) -> list[str]:
    """Who can triage a sensitive idea: the configured triage reviewers of this company (demo: TRIAGE_USER_IDS);
    a company without any falls back to its own active Reviewers, so a sensitive idea is never stranded."""
    people = session.exec(select(User)).all()  # this tenant only (tenant filter)
    named = [u.id for u in people if u.id in TRIAGE_USER_IDS and u.is_active]
    if named:
        return named
    return [u.id for u in people if u.is_active and Role.REV in (u.roles or []) and u.id != submitter.id]


@router.get("/ideas", response_model=list[IdeaSummary])
def list_ideas(status: Optional[str] = None, mine: bool = False, q: Optional[str] = None,
               department: Optional[str] = None, action: bool = False, idea_type: Optional[str] = None,
               user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Permitted ideas only (FR-14): normal ideas are company-discoverable; sensitive ones are
    excluded unless this user is authorised. No restricted title or count leaks."""
    stmt = select(Idea).order_by(Idea.created_at.desc(), Idea.id.desc())
    if status:
        stmt = stmt.where(Idea.status.in_(status.split(",")))
    if department:
        stmt = stmt.where(Idea.department == department)
    granted = granted_ids(session, user)
    rows = [i for i in session.exec(stmt).all() if can_view(session, user, i, granted)]
    if mine:
        rows = [i for i in rows if is_submitter(user, i)]
    if q:
        ql = q.lower()
        rows = [i for i in rows if ql in f"{i.id} {i.title} {i.department} {i.description} {i.submitter}".lower()]
    out = [summary(session, i, user) for i in rows]
    if action:
        out = [s for s in out if s.my_action]
    if idea_type:  # a type key, or "growth" for every business-growth type; uses the AI's reading if none chosen
        want = GROWTH_TYPES if idea_type == "growth" else {idea_type}
        out = [s for s in out if (s.idea_type or s.suggested_idea_type) in want]
    return out


@router.get("/ideas/{idea_id}")
def detail(idea_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    idea = get_idea(session, idea_id, user)
    by = lambda model: session.exec(select(model).where(model.idea_id == idea_id).order_by(model.id)).all()  # noqa: E731
    evals = by(Evaluation)
    route = compute_route(session, idea)
    rows = assignments(session, idea_id)
    from .programme import innovation_view
    from ..value import value_view
    return {
        "innovation": innovation_view(session, idea, user, evals[-1] if evals else None),
        "value": value_view(session, idea, evals[-1] if evals else None),
        "idea": idea,
        "evaluation": evals[-1] if evals else None,
        "evaluations": list(reversed(evals)),
        "revisions": by(IdeaRevision),
        "comments": by(Comment),
        "history": by(HistoryEvent),
        "decisions": by(Decision),
        "reviews": [{**a.model_dump(), "can_submit": can_review(user, idea, a),
                     "stale": a.status == "stale" or (a.status == "submitted" and a.reviewed_revision != idea.revision)}
                    for a in rows],
        "route": route if idea.status in Status.PRE_APPROVAL else None,
        "readiness": review_readiness(session, idea, route) if idea.status == Status.UNDER_REVIEW else None,
        "actions": actions(session, user, idea),
        "allowed_transitions": [a["to"] for a in actions(session, user, idea) if a["enabled"]],
        "can_revise": is_submitter(user, idea) and idea.status in REVISABLE,
        "can_route": (user.has(Role.REV, Role.DEP, Role.LDR) or is_line_manager(user, idea)) and not is_submitter(user, idea)
                     and idea.status in (Status.SUBMITTED, Status.UNDER_REVIEW, Status.PARKED),
        "is_submitter": is_submitter(user, idea),
        "is_manager": is_line_manager(user, idea),
        "manager": manager_view(session, idea),
        "initiative": initiative_ref(session, idea_id),
        # Each run's references resolved against the inputs that run used (its revision, profile, documents).
        "evidence_by_eval": (ebe := {e.id: resolve_for_evaluation(session, e) for e in evals if e.report}),
        "evidence": ebe.get(evals[-1].id, {}) if evals else {},
        "validations": by(ProblemValidation),
        "problems": problem_links(session, idea, user),
        "attachments": [file_public(a) for a in session.exec(
            select(Attachment).where(Attachment.idea_id == idea_id).order_by(Attachment.created_at)).all()],
    }


def problem_links(session: Session, idea: Idea, user: Actor) -> dict:
    """The problem statements this idea addresses (problems the viewer may not see are only counted)."""
    from ..problems import can_view_problem, linked_problems, problem_summary, visibility_mode
    mode = visibility_mode(session)
    items, hidden = [], 0
    for p in linked_problems(session, idea.id):
        if can_view_problem(session, user, p, mode):
            items.append({**problem_summary(session, p, user), "evidence": p.evidence, "affected": p.affected,
                          "frequency": p.frequency, "impact": p.impact})
        else:
            hidden += 1
    can_link = (is_submitter(user, idea) or is_line_manager(user, idea) or user.has(Role.REV, Role.DEP, Role.LDR))
    return {"items": items, "hidden": hidden, "can_link": can_link}


@router.put("/ideas/{idea_id}")
def revise_idea(idea_id: str, body: IdeaRevise, bg: BackgroundTasks, user: Actor = Depends(current_user),
                session: Session = Depends(get_session)):
    """New revision by the contributor (also used to accept AI coach suggestions). The original is kept.
    From Needs Revision this resubmits: earlier reviews become stale and must be re-confirmed."""
    idea = get_idea(session, idea_id, user)
    if not is_submitter(user, idea):
        raise HTTPException(403, "Only the submitter can revise this idea")
    if idea.status not in REVISABLE:
        raise HTTPException(409, "Ideas can be revised before review starts or when a reviewer has requested a revision")
    fields = dict(title=(body.title or "").strip() or idea.title, department=(body.department or idea.department),
                  description=body.description.strip(), expected_impact=(body.expected_impact or "").strip(),
                  details=clean_details(body), idea_type=body.idea_type or idea.idea_type)
    from ..innovation import check_submission, stage_meta
    from ..programme import for_idea
    programme = for_idea(session, idea)
    if programme:
        if not body.categories and idea.categories:
            body.categories = list(idea.categories)
        if not body.confidentiality_ack and programme.config.get("rules", {}).get("confidentiality_ack_required"):
            body.confidentiality_ack = True  # acknowledged at submission; the credential check still runs
        check_submission(programme, body, fields)
    if body.maturity_stage is None and idea.maturity_stage:
        body.maturity_stage = min(idea.maturity_stage, 6)
    meta = stage_meta(body, programme)
    if meta:
        fields["details"] = {**(fields["details"] or {}), **meta}
        idea.maturity_stage, idea.pathway = meta.get("maturity_stage", idea.maturity_stage), meta.get("pathway", idea.pathway)
        idea.categories = meta.get("categories", idea.categories)
    for k, v in fields.items():
        setattr(idea, k, v)
    idea.visibility = body.visibility
    idea.revision += 1
    old = idea.status
    rows = assignments(session, idea_id)
    if old == Status.NEEDS_REVISION:
        idea.status = Status.UNDER_REVIEW if (rows or idea.manager_id) else Status.SUBMITTED
        for a in rows:
            if a.status == "submitted":
                a.status = "stale"
                session.add(a)
    idea.updated_at = utcnow()
    session.add(idea)
    session.add(IdeaRevision(idea_id=idea.id, revision=idea.revision, change_note=body.change_note,
                             author=user.name, **fields))
    if body.attachment_ids:
        from .files import link_to_idea
        link_to_idea(session, user, idea.id, body.attachment_ids)
    note = body.change_note or ""
    if old == Status.NEEDS_REVISION and any(a.status == "stale" for a in rows):
        note = (note + " " if note else "") + "Earlier reviews marked stale; reviewers must re-confirm."
    audit(session, "revised", user.name, actor_id=user.id, idea_id=idea.id, revision=idea.revision,
          from_status=old, to_status=idea.status, note=note or None)
    session.commit()
    session.refresh(idea)
    schedule_evaluation(session, bg, idea)
    return detail(idea.id, user, session)


@router.post("/ideas/{idea_id}/comments", status_code=201)
def add_comment(idea_id: str, body: CommentIn, user: Actor = Depends(current_user),
                session: Session = Depends(get_session)):
    idea = get_idea(session, idea_id, user)
    c = Comment(idea_id=idea_id, revision=idea.revision, author=user.name, author_id=user.id,
                role=user.role_label, body=body.body)
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


@router.post("/ideas/{idea_id}/routing")
def set_routing(idea_id: str, body: RoutingIn, user: Actor = Depends(current_user),
                session: Session = Depends(get_session)):
    """Reviewer confirms participating departments, required reviews and the policy inputs.
    The AI only proposes departments; it never assigns."""
    idea = get_idea(session, idea_id, user)
    if not (user.has(Role.REV, Role.DEP, Role.LDR) or is_line_manager(user, idea)):
        raise HTTPException(403, "Only the reporting manager, a reviewer or an approver can confirm routing")
    if is_submitter(user, idea):
        raise HTTPException(403, "You cannot route your own idea; another reviewer must triage it")
    if idea.status not in (Status.SUBMITTED, Status.UNDER_REVIEW, Status.PARKED):
        raise HTTPException(409, f"Routing cannot change while the idea is {idea.status}")
    allowed = idea_departments(session)
    bad = [d for d in body.departments if d not in allowed]
    if bad:
        raise HTTPException(422, f"Unknown department(s): {', '.join(bad)}")
    depts = list(dict.fromkeys(body.departments))
    idea.participating_departments = depts
    idea.company_wide = body.company_wide
    idea.investment_inr, idea.risk_level, idea.sensitive_data = body.investment_inr, body.risk_level, body.sensitive_data
    idea.routing_confirmed_by, idea.routing_confirmed_at, idea.updated_at = user.name, utcnow(), utcnow()
    if not idea.reviewer:
        idea.reviewer = user.name
    from ..policy import active_policy
    idea.route_policy_version = active_policy(session).version  # pin (D-03)
    session.add(idea)
    route = compute_route(session, idea)
    rows = assignments(session, idea_id)
    have_dept = {a.department for a in rows if a.kind == "department"}
    have_sme = {a.sme_area for a in rows if a.kind == "sme"}
    review_depts = [d for d in body.consult_departments if d in depts]  # consults only, when asked
    keep = review_depts
    for a in rows:  # drop pending reviews for departments no longer involved (submitted ones are kept)
        if a.kind == "department" and a.department not in keep and a.status == "pending":
            session.delete(a)
    # With a reporting manager, the manager reviews the idea; other departments are consults only when
    # explicitly requested (consult_departments). Without one, every participating department reviews.
    for d in review_depts:
        if d not in have_dept:
            session.add(ReviewAssignment(idea_id=idea_id, kind="department", department=d, assigned_by=user.name))
    areas = list(dict.fromkeys(body.sme_areas))
    specialists = {u.sme_area for u in session.exec(select(User)).all()
                   if u.is_active and Role.SME in (u.roles or []) and u.sme_area}
    missing = [a for a in areas if a not in specialists and a not in have_sme]
    if missing:  # nobody could ever submit it, so the idea would be stuck in review
        raise HTTPException(422, f"No {' or '.join(missing)} specialist is set up in this company yet. "
                                 "Ask your admin to give someone that specialist area, or choose another consult.")
    for a in rows:  # drop pending consults that were deselected (submitted ones are kept)
        if a.kind == "sme" and a.sme_area not in areas and a.status == "pending":
            session.delete(a)
            have_sme.discard(a.sme_area)
    if route.get("sme_required") and not areas and not have_sme and "security" in specialists:
        areas = ["security"]  # GUESS: high risk / privacy defaults to a security specialist
    for area in areas:
        if area not in have_sme:
            session.add(ReviewAssignment(idea_id=idea_id, kind="sme", department=SME_DEPARTMENT[area], sme_area=area,
                                         assigned_by=user.name))
    session.flush()
    grant_routed(session, idea, route)
    inv = "not confirmed" if idea.investment_inr is None else f"INR {idea.investment_inr:,.0f}"
    audit(session, "routing", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"Departments: {', '.join(depts)}{' (company-wide)' if body.company_wide else ''}; "
               f"SME: {', '.join(areas) or 'none'}; investment {inv}; risk {idea.risk_level or 'not confirmed'}; "
               f"sensitive data {idea.sensitive_data}. Route: {route['label']} (policy v{route['policy_version']})."
               + (f" Note: {body.note}" if body.note else ""))
    session.commit()
    return detail(idea_id, user, session)


@router.post("/ideas/{idea_id}/reroute")
def reroute(idea_id: str, body: RerouteIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Decision D-03: move a routed idea onto the active policy version, explicitly and with a reason.
    Old and new route are written to the audit trail; earlier decisions keep their versions."""
    from ..policy import active_policy
    idea = get_idea(session, idea_id, user)
    if not (user.has(Role.REV) or is_line_manager(user, idea)):
        raise HTTPException(403, "Only the reporting manager or a reviewer can re-route an idea")
    if is_submitter(user, idea):
        raise HTTPException(403, "You cannot re-route your own idea")
    if idea.status not in (Status.SUBMITTED, Status.UNDER_REVIEW, Status.DECISION_PENDING, Status.PARKED):
        raise HTTPException(409, f"An idea that is {idea.status} cannot be re-routed")
    old = compute_route(session, idea)
    active = active_policy(session)
    if not old["route_outdated"]:
        raise HTTPException(409, f"Already routed under the active policy v{active.version}")
    idea.route_policy_version, idea.updated_at = active.version, utcnow()
    session.add(idea)
    new = compute_route(session, idea)
    grant_routed(session, idea, new)
    audit(session, "routing", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"Re-routed from policy v{old['policy_version']} ({old['label']}) to v{new['policy_version']} "
               f"({new['label']}). Reason: {body.reason}")
    session.commit()
    return detail(idea_id, user, session)


@router.post("/ideas/{idea_id}/reviews/{assignment_id}")
def submit_review(idea_id: str, assignment_id: int, body: ReviewIn, user: Actor = Depends(current_user),
                  session: Session = Depends(get_session)):
    """Each assigned department or specialist records its own independent recommendation (FR-10)."""
    idea = get_idea(session, idea_id, user)
    a = session.get(ReviewAssignment, assignment_id)
    if not a or a.idea_id != idea_id:
        raise HTTPException(404, "Review assignment not found")
    if not can_review(user, idea, a):
        who = f"a {a.sme_area} specialist" if a.kind == "sme" else f"a {a.department} reviewer"
        raise HTTPException(403, f"Only {who} can submit this review while the idea is Under Review"
                                 + (" (you cannot review your own idea)" if is_submitter(user, idea) else ""))
    a.status, a.recommendation, a.comments, a.blocking = "submitted", body.recommendation, body.comments, body.blocking
    a.reviewer_id, a.reviewer_name, a.reviewed_revision, a.submitted_at = user.id, user.name, idea.revision, utcnow()
    session.add(a)
    label = f"{a.department} review" if a.kind == "department" else f"{a.sme_area} SME review"
    audit(session, "review", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          note=f"{label}: {body.recommendation.replace('_', ' ')}{' (blocking concern)' if body.blocking else ''}. {body.comments}")
    session.commit()
    return detail(idea_id, user, session)


@router.post("/ideas/{idea_id}/transition")
def transition(idea_id: str, body: TransitionIn, user: Actor = Depends(current_user),
               session: Session = Depends(get_session)):
    idea = get_idea(session, idea_id, user)
    ok, why, code = check_code(session, user, idea, body.to_status)
    if not ok:
        raise HTTPException(code, why)
    reason = (body.reason or "").strip()
    if body.to_status in REASON_REQUIRED and not reason:
        raise HTTPException(422, f"A reason is required for {body.to_status}")
    old = idea.status
    route = compute_route(session, idea)
    idea.status, idea.updated_at = body.to_status, utcnow()
    if body.to_status == Status.UNDER_REVIEW and not idea.reviewer:
        idea.reviewer = user.name
    session.add(idea)
    if body.to_status in DECISIONS or (old == Status.DECISION_PENDING and body.to_status == Status.NEEDS_REVISION):
        ev = latest_eval(session, idea_id)
        session.add(Decision(idea_id=idea_id, revision=idea.revision, outcome=body.to_status, reason=reason,
                             actor_id=user.id, actor_name=user.name, policy_version=route["policy_version"],
                             route=route["route"], route_detail=route, ai_score=ev.weighted_score if ev else None))
        reason = f"{reason} [policy v{route['policy_version']}, {route['label']}]"
    audit(session, "status_changed", user.name, actor_id=user.id, idea_id=idea_id, revision=idea.revision,
          from_status=old, to_status=body.to_status, note=reason or None)
    if body.to_status == Status.APPROVED:
        hand_to_submitter(session, idea, user)
    session.commit()
    return detail(idea_id, user, session)


def hand_to_submitter(session: Session, idea: Idea, approver: Actor) -> None:
    """On approval the submitting employee owns the project by default: an initiative is opened with them as
    lead owner. They build the team and keep status and milestones up to date. An approver can still reassign."""
    from delivery.models import Initiative
    if initiative_ref(session, idea.id):
        return
    owner = session.get(User, idea.submitter_id) if idea.submitter_id else None
    if not owner or not owner.is_active:
        return  # merged or legacy ideas: an approver assigns the owner on the Initiatives page
    session.add(Initiative(title=idea.title, summary=idea.expected_impact or "", source_idea_ids=idea.id,
                           owner=owner.name, owner_id=owner.id, assigned_by=approver.name))
    audit(session, "ownership", approver.name, actor_id=approver.id, idea_id=idea.id, revision=idea.revision,
          note=f"{owner.name} (the submitter) owns the project and can now build a team and update its status.")


def initiative_ref(session: Session, idea_id: str) -> Optional[dict]:
    from delivery.models import Initiative
    for i in session.exec(select(Initiative).where(Initiative.source_idea_ids.contains(idea_id))).all():
        if idea_id in i.source_idea_ids.split(","):
            return {"id": i.id, "title": i.title, "owner": i.owner, "owner_id": i.owner_id, "stage": i.stage,
                    "health": i.health, "contributors": i.contributors}
    return None


def manager_view(session: Session, idea: Idea) -> Optional[dict]:
    u = session.get(User, idea.manager_id) if idea.manager_id else None
    return {"id": u.id, "name": u.name, "title": u.title, "department": u.department} if u else None


@router.post("/ideas/{idea_id}/evaluate", status_code=202)
def evaluate(idea_id: str, bg: BackgroundTasks, body: EvaluateIn = EvaluateIn(),
             user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Retry or re-run the AI (any provider/model) on the current revision, or on an explicitly chosen one."""
    idea = get_idea(session, idea_id, user)
    if body.revision is not None and not session.exec(select(IdeaRevision).where(
            IdeaRevision.idea_id == idea_id, IdeaRevision.revision == body.revision)).first():
        raise HTTPException(404, f"{idea_id} has no revision {body.revision}")
    if not (is_submitter(user, idea) or user.has(Role.REV, Role.SME, Role.DEP, Role.LDR, Role.ADM)):
        raise HTTPException(403, "Not allowed")
    if body.provider:
        from ..secrets_store import company_credentials
        with company_credentials(session):
            try:
                resolve(body.provider)
            except ProviderError as e:
                raise HTTPException(400, str(e))
    return schedule_evaluation(session, bg, idea, body.provider, body.model, body.revision)
