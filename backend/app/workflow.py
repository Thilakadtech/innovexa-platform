"""Lifecycle (PRD section 3): allowed transitions, who may make them, and their guards.

Main path: Submitted -> Under Review -> Decision Pending -> Approved -> In Implementation
-> Implemented -> Impact Verified -> Closed. Side paths: Needs Revision, Rejected, Parked,
Withdrawn. The implementation statuses are moved by the delivery module (owner start and
completion, independent verification), never directly through /transition.
"""
from __future__ import annotations

from sqlmodel import Session

from .auth import Actor, is_line_manager, is_submitter
from .models import Idea, Role, Status as S
from .policy import can_decide, compute_route, review_readiness

TRANSITIONS = {
    S.SUBMITTED: [S.UNDER_REVIEW, S.WITHDRAWN],
    # Approved/Rejected straight from review: the reporting manager (or department head) deciding within
    # the budget limit. Above the limit the manager uses "Send to leadership" (Decision Pending).
    S.UNDER_REVIEW: [S.APPROVED, S.REJECTED, S.DECISION_PENDING, S.NEEDS_REVISION, S.WITHDRAWN],
    S.NEEDS_REVISION: [S.WITHDRAWN],  # the submitter resubmits via PUT /ideas/{id}
    S.DECISION_PENDING: [S.APPROVED, S.REJECTED, S.PARKED, S.NEEDS_REVISION, S.WITHDRAWN],
    S.PARKED: [S.UNDER_REVIEW],
    S.IMPACT_VERIFIED: [S.CLOSED],
}
REASON_REQUIRED = {S.NEEDS_REVISION, S.APPROVED, S.REJECTED, S.PARKED, S.WITHDRAWN, S.CLOSED}
DECISIONS = {S.APPROVED, S.REJECTED, S.PARKED}

LABELS = {
    S.UNDER_REVIEW: "Start review", S.DECISION_PENDING: "Send for decision", S.NEEDS_REVISION: "Ask for changes",
    S.APPROVED: "Approve", S.REJECTED: "Reject", S.PARKED: "Park", S.WITHDRAWN: "Withdraw", S.CLOSED: "Close",
}


class Denied:
    INVALID = 409   # transition does not exist from this status
    FORBIDDEN = 403  # wrong person
    GUARD = 409     # right person, but a precondition is not met


def check(session: Session, actor: Actor, idea: Idea, to: str) -> tuple[bool, str]:
    ok, why, _ = check_code(session, actor, idea, to)
    return ok, why


def check_code(session: Session, actor: Actor, idea: Idea, to: str) -> tuple[bool, str, int]:
    """(allowed, explanation, http code). Used both to list actions and to enforce them."""
    ok, why = _check(session, actor, idea, to)
    if ok:
        return True, "", 200
    if to not in TRANSITIONS.get(idea.status, []):
        return False, why, Denied.INVALID
    return False, why, (Denied.GUARD if why.startswith(GUARD_PREFIXES) else Denied.FORBIDDEN)


GUARD_PREFIXES = ("Confirm ", "Not ready:", "A reviewer must confirm")


def _check(session: Session, actor: Actor, idea: Idea, to: str) -> tuple[bool, str]:
    frm = idea.status
    if to not in TRANSITIONS.get(frm, []):
        return False, f"Cannot move from {frm} to {to}."
    if to == S.WITHDRAWN:
        return (True, "") if is_submitter(actor, idea) else (False, "Only the submitter can withdraw.")
    manager = is_line_manager(actor, idea)
    if frm == S.SUBMITTED and to == S.UNDER_REVIEW:
        if not (actor.has(Role.REV, Role.DEP, Role.LDR) or manager):
            return False, "Only the reporting manager, a reviewer or an approver can start the review."
        if not idea.participating_departments:
            return False, "Confirm the participating departments and reviewers first."
        return True, ""
    if frm == S.PARKED and to == S.UNDER_REVIEW:
        if not actor.has(Role.REV, Role.DEP, Role.LDR):
            return False, "Only a reviewer or approver can revisit a parked idea."
        return True, ""
    if frm == S.UNDER_REVIEW and to == S.NEEDS_REVISION:
        return (True, "") if (actor.has(Role.REV, Role.SME, Role.DEP, Role.LDR) or manager) else (
            False, "Only the reporting manager, a reviewer or a specialist can ask for changes.")
    if frm == S.UNDER_REVIEW and to == S.DECISION_PENDING:
        if not (actor.has(Role.REV) or manager):
            return False, "Only the reporting manager or a reviewer can send an idea for decision."
        ready = review_readiness(session, idea, compute_route(session, idea))
        return (True, "") if ready["ready"] else (False, "Not ready: " + " ".join(ready["blockers"]))
    if frm == S.UNDER_REVIEW and to in (S.APPROVED, S.REJECTED):
        route = compute_route(session, idea)
        if actor.has(Role.LDR) and route["route"] != "hold":
            # Leadership decides directly on any route: no hand-off to itself (user feedback, 10 Dec).
            ok, why = can_decide(actor, idea, route)
            if not ok:
                return False, why
            if to == S.APPROVED:
                ready = review_readiness(session, idea, route)
                if not ready["ready"]:
                    return False, "Not ready: " + " ".join(ready["blockers"])
            return True, ""
        if route["route"] == "leadership":
            return False, "Above the budget limit: send it to leadership for the decision."
        if route["route"] not in ("manager", "department_head"):
            return False, route.get("next_action") or "Not allowed."
        ok, why = can_decide(actor, idea, route)
        if not ok:
            return False, why
        if to == S.APPROVED:
            ready = review_readiness(session, idea, route)
            if not ready["ready"]:
                return False, "Not ready: " + " ".join(ready["blockers"])
        return True, ""
    if frm == S.DECISION_PENDING:  # Approved / Rejected / Parked / Needs Revision
        return can_decide(actor, idea, compute_route(session, idea))
    if to == S.CLOSED:
        if is_submitter(actor, idea):
            return False, "The submitter cannot close their own idea."
        return (True, "") if actor.has(Role.REV, Role.DEP, Role.LDR) else (False, "Only a reviewer or approver can close.")
    return False, "Not allowed."


def actions(session: Session, actor: Actor, idea: Idea) -> list[dict]:
    out = []
    route = None
    for to in TRANSITIONS.get(idea.status, []):
        ok, why = check(session, actor, idea, to)
        direct = idea.status == S.UNDER_REVIEW and to in (S.APPROVED, S.REJECTED)
        if direct:  # only shown to the person who can decide here (or is blocked only by readiness)
            relevant = ok or why.startswith("Not ready:")
        else:
            relevant = ok or (to != S.WITHDRAWN and _role_relevant(actor, idea, to))
        if relevant:
            label = LABELS.get(to, to)
            if idea.status == S.UNDER_REVIEW and to == S.DECISION_PENDING:
                route = route or compute_route(session, idea)
                if route["route"] == "leadership":
                    label = "Endorse and send to leadership"
                if any(a.get("to") == S.APPROVED and a["enabled"] for a in out):
                    continue  # the decider approves directly; no extra hand-off step
            out.append({"to": to, "label": label, "enabled": ok, "why": why,
                        "reason_required": to in REASON_REQUIRED})
    return out


def _role_relevant(actor: Actor, idea: Idea, to: str) -> bool:
    """Show a disabled action (with its reason) only to people who would normally act on it."""
    if idea.status == S.DECISION_PENDING:
        return actor.has(Role.DEP, Role.LDR)
    if is_line_manager(actor, idea):
        return True
    return actor.has(Role.REV, Role.SME, Role.DEP, Role.LDR) and not is_submitter(actor, idea)
