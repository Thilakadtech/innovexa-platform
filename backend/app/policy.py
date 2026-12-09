"""Approval policy (PRD section 6, FR-12) and review readiness.

Workflow (user decision, 9 Dec 2026): an idea goes to the submitter's reporting manager, who triages,
reviews and approves it, acting as the department head for that person. Leadership only approves when
the investment is above the company's budget limit. Specialists and other departments are optional
consults the manager can add; once added, their reviews must be in before the decision.

Precedence, top-down:
  1. Missing investment, risk, sensitivity or scope -> HOLD (no approval possible).
  2. Investment above the company limit -> the manager (or a reviewer) endorses it, leadership approves.
  3. The submitter has a reporting manager -> that manager approves (leadership may also).
  4. No reporting manager (fallback) -> any reviewer triages; the department head of the idea's first
     participating department approves after the department reviews.
High risk or sensitive data only recommends a specialist consult; it no longer forces leadership.

Decision D-03 (explicit re-routing): once a reviewer confirms routing, the idea is pinned to the
policy version in force at that moment. A later policy change does NOT silently re-route it; the
idea is flagged "route outdated" and a reviewer re-routes it explicitly (audited, old and new route
recorded). Ideas not yet routed follow the active policy. A decision stores the policy version
and route it was made under, so history is never rewritten.

A policy that no administrator has confirmed (the seeded example in a real tenant) puts every route
on hold: missing routing inputs block approval instead of falling back to a global default.
"""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from .auth import Actor, is_line_manager, is_submitter
from .config import DEFAULT_THRESHOLD_INR
from .models import ApprovalPolicy, Idea, ReviewAssignment, Role, User

RISK_LEVELS = ("low", "medium", "high")


def active_policy(session: Session) -> ApprovalPolicy:
    p = session.exec(select(ApprovalPolicy).order_by(ApprovalPolicy.version.desc())).first()
    if not p:
        from .company import is_demo_tenant
        note = ("POC default (fictional example threshold)" if is_demo_tenant(session) else
                "UNCONFIRMED example threshold from the POC: an administrator must review and set this policy")
        p = ApprovalPolicy(version=1, threshold_inr=DEFAULT_THRESHOLD_INR, note=note)
        session.add(p)
        session.commit()
        session.refresh(p)
    return p


def inr(v: float) -> str:
    return "INR " + f"{v:,.0f}"


def policy_version(session: Session, version: int) -> Optional[ApprovalPolicy]:
    return session.exec(select(ApprovalPolicy).where(ApprovalPolicy.version == version)).first()


def policy_confirmed(session: Session, p: ApprovalPolicy) -> bool:
    from .company import is_demo_tenant
    return p.created_by != "system" or is_demo_tenant(session)


def compute_route(session: Session, idea: Idea, policy: Optional[ApprovalPolicy] = None) -> dict:
    active = active_policy(session)
    pinned = policy_version(session, idea.route_policy_version) if idea.route_policy_version and not policy else None
    p = policy or pinned or active
    depts = list(idea.participating_departments or [])
    missing = []
    if not policy_confirmed(session, p):
        missing.append("an approval policy confirmed by an administrator")
    if idea.investment_inr is None:
        missing.append("confirmed investment (INR, 0 is valid)")
    if idea.risk_level not in RISK_LEVELS:
        missing.append("risk level")
    if idea.sensitive_data is None:
        missing.append("security/privacy sensitivity")
    if not depts:
        missing.append("participating departments (scope)")
    out = {"policy_version": p.version, "threshold_inr": p.threshold_inr, "missing": missing,
           "active_policy_version": active.version, "route_outdated": p.version != active.version,
           "reasons": [], "sme_required": False, "sme_recommended": False, "required_departments": depts,
           "approver_roles": [], "approver_department": None}
    if missing:
        out.update(route="hold", label="On hold",
                   next_action="A reviewer must confirm: " + ", ".join(missing) + ".")
        out["reasons"].append("Approval is blocked until the policy inputs are confirmed.")
        return out
    above = idea.investment_inr > p.threshold_inr
    manager = _manager(session, idea)
    if idea.risk_level == "high" or idea.sensitive_data:
        out["sme_recommended"] = True
        out["reasons"].append("High risk or security/privacy-sensitive: a specialist consult is recommended "
                              "before the decision.")
    if above:
        out.update(route="leadership", label="Leadership approval", approver_roles=[Role.LDR])
        who = f"{manager.name} (reporting manager)" if manager else "a reviewer"
        out["reasons"].append(f"Investment {inr(idea.investment_inr)} is above the {inr(p.threshold_inr)} "
                              f"company limit: {who} endorses it, then leadership approves.")
    elif manager:
        out.update(route="manager", label=f"{manager.name} (reporting manager)", approver_roles=[Role.LDR],
                   approver_id=manager.id, approver_name=manager.name, required_departments=[])
        out["reasons"].append(f"Investment {inr(idea.investment_inr)} is within the {inr(p.threshold_inr)} company "
                              f"limit: {manager.name}, the submitter's reporting manager, makes the final decision.")
    else:
        out.update(route="department_head", label=f"{depts[0]} department head",
                   approver_roles=[Role.DEP, Role.LDR], approver_department=depts[0])
        out["reasons"].append(f"No reporting manager is set for the submitter, and the investment "
                              f"{inr(idea.investment_inr)} is within {inr(p.threshold_inr)}: the {depts[0]} "
                              f"department head decides after the department reviews.")
    if manager:
        out["required_departments"] = []  # other departments are optional consults the manager adds
        out["manager_id"], out["manager_name"] = manager.id, manager.name
    if out["route"] == "manager":
        out["next_action"] = f"{out['manager_name']} reviews it and approves, rejects or asks for changes."
    elif out["route"] == "leadership":
        out["next_action"] = "Collect any consults, then send it to leadership for the decision."
    else:
        out["next_action"] = "Collect the required reviews, then move to Decision Pending."
    if out["route_outdated"]:
        out["reasons"].append(f"Routed under policy v{p.version}; policy v{active.version} is now active. "
                              "A reviewer can re-route explicitly; until then this route stands.")
    return out


def _manager(session: Session, idea: Idea) -> Optional[User]:
    if not idea.manager_id:
        return None
    u = session.get(User, idea.manager_id)
    return u if u and u.is_active and u.id != idea.submitter_id else None


def can_decide(actor: Actor, idea: Idea, route: dict) -> tuple[bool, str]:
    """Is this person an eligible approver for the idea under its current route?"""
    if is_submitter(actor, idea):
        return False, "Self-approval is blocked: route the decision to another eligible approver."
    r = route["route"]
    if r == "hold":
        return False, route["next_action"]
    if actor.has(Role.LDR):
        return True, "Leadership"
    if r == "manager" and actor.id == route.get("approver_id") and is_line_manager(actor, idea):
        return True, "Reporting manager"
    if r == "department_head" and actor.has(Role.DEP) and actor.department == route["approver_department"]:
        return True, f"{actor.department} department head (delegated authority)"
    who = ("leadership" if r == "leadership" else f"{route.get('approver_name')} (reporting manager) or leadership"
           if r == "manager" else f"the {route['approver_department']} department head or leadership")
    return False, f"This decision needs {who}."


def review_readiness(session: Session, idea: Idea, route: dict) -> dict:
    """Can the idea move from Under Review to Decision Pending? (PRD transition guard)"""
    rows = session.exec(select(ReviewAssignment).where(ReviewAssignment.idea_id == idea.id)).all()
    blockers = []
    if not rows and not idea.manager_id:
        blockers.append("No reviewers assigned yet.")
    for a in rows:
        if not a.required:
            continue
        who = f"{a.department} review" if a.kind == "department" else f"{a.sme_area or 'specialist'} SME review"
        if a.status == "pending":
            blockers.append(f"{who} is pending.")
        elif a.status == "stale" or a.reviewed_revision != idea.revision:
            blockers.append(f"{who} is stale (idea was revised); the reviewer must re-confirm.")
        elif a.blocking:
            blockers.append(f"{who} raised an unresolved blocking concern.")
    if route.get("sme_required") and not any(a.kind == "sme" for a in rows):
        blockers.append("Policy requires a specialist (SME) review: assign one.")
    covered = {a.department for a in rows if a.kind == "department"}
    for d in route.get("required_departments") or []:
        if d not in covered:
            blockers.append(f"No {d} review assigned.")
    if route["route"] == "hold":
        blockers.append(route["next_action"])
    return {"ready": not blockers, "blockers": blockers}
