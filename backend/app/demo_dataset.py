"""Clean demo dataset for the Demo Company (t-corvanta, fictional), and a tenant-scoped reset.

Why this exists: the live demo company collected QA and test entries, and its original samples predate the
problem-first flow. `apply_demo_dataset` wipes the demo company's *content* (problems, ideas, reviews,
decisions, AI reports, initiatives, links, history) and loads one coherent story that shows the whole product:

  problem with evidence -> validated by someone other than the filer -> ideas linked to it -> AI assessment ->
  manager or leadership decision with feedback -> initiative owned by the submitter -> measurement plan with
  baseline, approved target and independent verification -> verified business value.

Scope and safety:
- Only the demo tenant (DEMO_TENANT_ID, is_demo=True) is touched. Every delete names tenant_id explicitly
  and the session is bound to that tenant, so the tenancy guard refuses anything else.
- Company configuration is kept: company profile, approval policy, scoring criteria, settings (AI keys,
  departments), innovation programmes, company documents and people. Demo people get their reporting lines back.
- It runs once per DEMO_DATASET_VERSION: the version is stored in the tenant's settings, so restarts are no-ops.
  Bump the version to reload. DEMO_DATASET=off disables it (the test suite uses the legacy fixture seed).

All names, numbers, evidence ids and clients are invented.
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete
from sqlmodel import Session, select

from .config import DEMO_TENANT_ID
from .models import (AppSetting, Attachment, CompanyProfile, ApprovalPolicy, Decision, FileBlob, HistoryEvent, Idea,
                     IdeaProblem, IdeaRevision, InnovationProgramme, ProblemStatement, ProblemValidation,
                     ReviewAssignment, Status, Tenant, User)
from .tenancy import bind_tenant, tenant_classes

log = logging.getLogger("innovexa.demo")

DEMO_DATASET_VERSION = "2026-12-10-clean-v1"
VERSION_KEY = "demo_dataset_version"
# Tables that hold company configuration, never demo content: kept by the reset.
KEEP = {User, CompanyProfile, ApprovalPolicy, AppSetting, InnovationProgramme, Tenant}


def enabled() -> bool:
    return os.getenv("DEMO_DATASET", "on").lower() not in ("off", "false", "0")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------------------------------- reset

def wipe_demo_content(session: Session) -> dict:
    """Delete every content row of the demo tenant. Returns {table: rows deleted}. Caller commits."""
    import importlib
    for mod in ("delivery.models", "overlap.store"):  # register feature tables even outside the web app (CLI)
        try:
            importlib.import_module(mod)
        except ImportError:
            pass
    bind_tenant(session, DEMO_TENANT_ID)
    t = DEMO_TENANT_ID
    counts: dict = {}
    # Uploaded files behind idea/problem attachments (company documents are configuration and stay).
    atts = session.exec(select(Attachment).where(Attachment.tenant_id == t,
                                                 Attachment.purpose != "company")).all()
    for a in atts:
        blob = session.get(FileBlob, f"{t}/{a.id}")
        if blob:
            session.delete(blob)
        session.delete(a)
    counts["attachment"] = len(atts)
    session.flush()
    # Children before parents (initiative children carry foreign keys to initiative / impactmetric).
    order = ["measurement", "milestone", "statusupdate", "initiativeoutcome", "reviewevent", "impactmetric",
             "initiative"]
    classes = [c for c in tenant_classes() if c not in KEEP and c is not Attachment]
    classes.sort(key=lambda c: order.index(c.__tablename__) if c.__tablename__ in order else -1)
    for cls in classes:
        res = session.exec(delete(cls).where(cls.tenant_id == t))  # explicit tenant filter, never global
        counts[cls.__tablename__] = res.rowcount or 0
    return counts


def _set_version(session: Session, value: str) -> None:
    row = session.get(AppSetting, (DEMO_TENANT_ID, VERSION_KEY))
    if row:
        row.value = value
    else:
        row = AppSetting(tenant_id=DEMO_TENANT_ID, key=VERSION_KEY, value=value)
    session.add(row)


def apply_demo_dataset(engine, force: bool = False) -> Optional[dict]:
    """Wipe and reload the demo company once per DEMO_DATASET_VERSION. Returns the delete counts, or None
    when nothing was done (disabled, no demo tenant, or already on this version)."""
    if not enabled() and not force:
        return None
    with Session(engine) as session:
        tenant = session.get(Tenant, DEMO_TENANT_ID)
        if not tenant or not tenant.is_demo:
            return None
        bind_tenant(session, DEMO_TENANT_ID)
        row = session.get(AppSetting, (DEMO_TENANT_ID, VERSION_KEY))
        if row and row.value == DEMO_DATASET_VERSION and not force:
            return None
        counts = wipe_demo_content(session)
        session.commit()
        build(session, engine)
        _set_version(session, DEMO_DATASET_VERSION)
        session.commit()
    log.warning("Demo company %s reset and reloaded (dataset %s). Removed: %s", DEMO_TENANT_ID,
                DEMO_DATASET_VERSION, {k: v for k, v in counts.items() if v})
    return counts


# ---------------------------------------------------------------------------------------------------- dataset

# Problems: (key, filer, department, days ago, title, statement, affected, frequency, impact, evidence, supporters,
#            validation or None: (validator id, status, source, note, days ago), problem status)
PROBLEMS = [
    ("staging", "u-priya", "QA", 78,
     "QA and Dev keep overwriting each other on shared staging",
     "There are three shared staging servers and no way to reserve one. Developers deploy branches while QA "
     "regression runs are in progress, the run breaks, and testers lose the afternoon re-running it.",
     "4 QA squads (14 testers) and the developers who deploy to staging",
     "Several times a week, worst in the week before a release",
     "About 5 hours of blocked testing per squad per week, and late release sign-offs.",
     "23 Jira tickets tagged 'staging clash' in the last 8 weeks (QA-STG board). The QA leads' blocked-time "
     "sheet shows 4.8-5.3 hours per squad per week. 2 of the last 6 releases slipped a day because of re-runs.",
     ["u-rahul", "u-arjun"],
     ("u-ravi", "validated", "engineering",
      "Checked the QA-STG board and deploy logs: 23 clashes in 8 weeks confirmed, matches the blocked-time sheet.", 74),
     "open"),
    ("migrations", "u-sneha", "DBA", 64,
     "Risky database migrations reach production and cause hotfixes",
     "Migration scripts in pull requests are reviewed by hand. Locking ALTER statements, missing indexes and "
     "missing rollback steps are sometimes missed and only show up in production.",
     "DBA team, developers waiting on reviews, and clients during outages",
     "3 production incidents last quarter; every migration PR waits for a DBA",
     "3 migration hotfixes last quarter (one 40-minute outage for a client). Median review wait is 20 hours.",
     "Incident reports INC-2291, INC-2307 and INC-2344 name a migration as root cause. Git host data: median "
     "20 hours from migration PR opened to DBA approval in Q3 2026.",
     ["u-rahul"],
     ("u-lakshmi", "validated", "department_head",
      "Read the three incident reports and the Q3 review-time export; both confirm the problem.", 60),
     "open"),
    ("pii", "u-farhan", "Security", 112,
     "Customer personal data is copied into QA environments",
     "Production snapshots are cloned into QA every week with real customer emails, phone numbers and PAN "
     "numbers. Masking is a manual script that is often skipped under time pressure.",
     "Customers whose data is exposed; the QA team; the company in the data-protection audit",
     "Every weekly QA refresh (4 to 5 times a month)",
     "Open internal-audit finding with a fix-by date; a breach would mean regulatory fines and lost client trust.",
     "Internal audit finding AUD-2026-14 (high). A spot check of 3 QA databases found unmasked PII in all 3. "
     "Refresh job logs show the scrub script ran on 6 of 17 clones.",
     ["u-sneha", "u-lakshmi"],
     ("u-lakshmi", "validated", "security",
      "Confirmed with the audit report and my own spot check of the QA databases.", 108),
     "solved"),
    ("invoices", "u-kavya", "Finance", 34,
     "Client invoices are disputed because leave is missing from billing",
     "Billing sheets for time-and-material clients are built from timesheets. When someone is on leave that "
     "is not in the client's sheet, the invoice is wrong and the client disputes it.",
     "Finance (billing), project managers, and 5 time-and-material clients",
     "Every month-end; 7 disputed invoices in Q3",
     "INR 3.2 lakh of payments delayed by 3-6 weeks in Q3 and about 12 hours a month of Finance rework.",
     "Q3 dispute log: 7 disputes, 6 traced to leave mismatches. Finance rework hours from the team's time sheet.",
     ["u-vikram"],
     ("u-nisha", "partially_validated", "process_owner",
      "6 of 7 disputes confirmed as leave mismatches. The 12 hours of rework is Finance's estimate, not yet measured.", 30),
     "open"),
    ("fraud", "u-isha", "Sales", 50,
     "ClaimDesk insurers are losing money to duplicate and fraudulent claims",
     "Insurers using our ClaimDesk product check suspicious claims by hand in spreadsheets. They ask us for "
     "automated fraud checks and say they will look at other vendors if we cannot offer it.",
     "3 of our 6 ClaimDesk insurer clients and their claims teams",
     "Raised in every quarterly business review since Q2",
     "Renewal risk for ClaimDesk accounts; an unmet need that clients say they would pay for.",
     "QBR notes from 3 insurers (Q2-Q3 2026) asking for fraud alerts. One insurer's RFP for next year lists "
     "fraud detection as mandatory.",
     ["u-karan"],
     ("u-sunita", "validated", "customer",
      "Joined two of the QBRs; the ask and the RFP requirement are real.", 46),
     "open"),
    ("stockouts", "u-karan", "Product", 22,
     "ShopLens store managers find out about stockouts too late",
     "ShopLens shows stock levels on a dashboard, but store managers are on the shop floor, not at a desk. "
     "Fast-moving items run out before anyone looks.",
     "Store managers at 14 retail customers of ShopLens",
     "Weekly at busy stores",
     "Lost sales for our customers and churn risk for ShopLens at renewal.",
     "9 of 14 ShopLens customers asked for mobile stock alerts in support tickets (SUP-1180 and others).",
     ["u-isha"],
     ("u-anita", "partially_validated", "customer",
      "Ticket count confirmed. We do not yet know how many stockouts an alert would have prevented.", 18),
     "open"),
    ("checkout", "u-isha", "Sales", 12,
     "Shoppers abandon checkout in a retail client's mobile app",
     "Our retail client's app has a five-step checkout. The client's analytics show most shoppers drop out "
     "before paying, and the client is asking us what we can do before their contract renewal.",
     "The client's mobile shoppers; the client's e-commerce team; our account",
     "Every day",
     "68% cart abandonment reported by the client; our account renewal is in 4 months.",
     "Client's analytics export shared on the October steering call: 68% abandonment, most at the address step.",
     [],
     None,
     "open"),
    ("rooms", "u-meera", "Admin", 6,
     "Meeting rooms are booked but left empty",
     "Rooms are booked for recurring meetings that no longer happen. People who need a room cannot find one "
     "and end up taking calls in the pantry.",
     "Everyone in the Bengaluru office (about 180 people)",
     "Daily, worst on Tuesdays and Wednesdays",
     "Lost time looking for rooms; client calls taken in noisy spaces.",
     "Facilities walk-through log for November: 41 booked-but-empty room slots in 4 weeks.",
     [],
     None,
     "open"),
]

# Ideas: (key, submitter, department, days ago, idea_type, title, description, expected_impact, details, problem keys)
IDEAS = [
    ("bot", "u-priya", "QA", 72, "internal_improvement",
     "Staging booking bot with auto-release",
     "A Teams bot that lets anyone reserve a staging server in 2-hour blocks, shows who has which server, and "
     "releases a booking automatically when the server has been idle for 30 minutes.",
     "Blocked testing down from about 5 to under 1 hour per squad per week; no more overwritten regression runs.",
     {"problem": "No way to reserve shared staging, so runs get overwritten.",
      "solution": "Teams booking bot with idle auto-release.",
      "affected_people": "14 testers in 4 squads, plus developers deploying to staging.",
      "evidence": "QA-STG board: 23 clashes in 8 weeks."},
     ["staging"]),
    ("lock", "u-arjun", "DevOps", 70, "internal_improvement",
     "CI deploy lock and nightly teardown for staging",
     "Make the CI/CD pipeline refuse a staging deploy while an automated test run holds the server, and spin "
     "down idle staging containers every night.",
     "No deployment collisions during test runs, and about a quarter off the staging cloud bill.",
     {"problem": "Deploys land on staging in the middle of test runs; idle containers run all night.",
      "solution": "Pipeline lock tied to the booking, plus a nightly teardown job.",
      "evidence": "Deploy logs: 6 collisions in September. Staging bill INR 4 lakh/month."},
     ["staging"]),
    ("tracker", "u-rahul", "Dev", 66, "internal_improvement",
     "Build our own project tracker to replace Jira",
     "Write an in-house tracker that also handles staging bookings, so we stop paying for Jira licences.",
     "Save the Jira licence cost and track staging bookings in the same tool.",
     {"solution": "In-house tracker with a bookings module."},
     ["staging"]),
    ("migcheck", "u-sneha", "DBA", 58, "internal_improvement",
     "Automated risk checks on migration pull requests",
     "A pull-request check that reads migration scripts and flags locking ALTER statements, missing indexes "
     "and missing rollback steps before a DBA reviews them.",
     "Fewer migration hotfixes and DBA review time down from 20 to about 12 hours.",
     {"problem": "Risky migrations slip through manual review.",
      "solution": "Rule-based PR check, with findings posted on the PR.",
      "evidence": "INC-2291, INC-2307, INC-2344; median review wait 20 hours."},
     ["migrations"]),
    ("masking", "u-lakshmi", "DBA", 104, "internal_improvement",
     "Automatic PII masking when production is cloned to QA",
     "Add a masking step to the snapshot clone pipeline that replaces customer emails, phone numbers, PAN and "
     "Aadhaar numbers with realistic fake values, and blocks the clone if masking fails.",
     "Every QA clone masked, the audit finding closed, and QA refresh time cut from 2 days to under a day.",
     {"problem": "Unmasked customer data lands in QA every week.",
      "solution": "Masking built into the clone pipeline; the clone fails closed.",
      "affected_people": "All customers in the production database; QA team.",
      "evidence": "AUD-2026-14; spot check found PII in 3 of 3 QA databases."},
     ["pii"]),
    ("leavecheck", "u-vikram", "PMO", 28, "internal_improvement",
     "Check leave against billing sheets before invoices go out",
     "Two days before month-end, compare approved leave in the HR system with each client billing sheet and "
     "send the project manager a list of mismatches to fix before the invoice is raised.",
     "Most leave-related invoice disputes avoided; about 12 hours a month of Finance rework saved.",
     {"problem": "Leave missing from client billing sheets causes disputed invoices.",
      "solution": "Pre-invoice mismatch report to project managers.",
      "evidence": "6 of 7 Q3 disputes were leave mismatches."},
     ["invoices"]),
    ("fraudaddon", "u-karan", "Product", 44, "new_product",
     "Fraud alert add-on for ClaimDesk",
     "A paid ClaimDesk add-on that flags duplicate and suspicious claims every morning, using the claims data "
     "ClaimDesk already holds. Insurers get a ranked list to check instead of a spreadsheet.",
     "New subscription revenue (about INR 4 lakh per insurer per year) and stronger ClaimDesk renewals.",
     {"problem": "Insurers check suspicious claims by hand and ask us for automation.",
      "solution": "Fraud and duplicate detection module sold as an add-on.",
      "target_customer": "Our 6 ClaimDesk insurers first, then new insurers.",
      "market_opportunity": "3 insurers asked for it; one RFP makes it mandatory.",
      "revenue_model": "Annual subscription per insurer, about INR 4 lakh."},
     ["fraud"]),
    ("whatsapp", "u-karan", "Product", 16, "product_improvement",
     "Low-stock WhatsApp alerts in ShopLens",
     "Send store managers a WhatsApp message when a fast-moving item is about to run out, using the stock data "
     "ShopLens already collects.",
     "Fewer stockouts for our retail customers and better ShopLens renewals.",
     {"problem": "Store managers find out about stockouts too late.",
      "solution": "WhatsApp alerts driven by ShopLens stock thresholds.",
      "target_customer": "Store managers at our 14 ShopLens customers."},
     ["stockouts"]),
    ("checkout1", "u-isha", "Sales", 9, "client_improvement",
     "One-page checkout for the retail client's app",
     "Offer the client a change request to replace their five-step checkout with one page: saved addresses, "
     "UPI autofill and a guest option.",
     "A 10-point drop in cart abandonment for the client, and a stronger case for our contract renewal.",
     {"problem": "68% of shoppers abandon checkout, mostly at the address step.",
      "solution": "One-page checkout with saved addresses and UPI autofill.",
      "target_customer": "The retail client's mobile shoppers.",
      "revenue_model": "Paid change request (about 6 weeks of work)."},
     ["checkout"]),
]


class _Builder:
    def __init__(self, session: Session, engine):
        self.s, self.engine = session, engine
        self.now = _now()
        self.people = {u.id: u for u in session.exec(select(User)).all()}
        self.prb: dict[str, ProblemStatement] = {}
        self.idea: dict[str, Idea] = {}

    def at(self, days: float, hours: float = 0) -> datetime:
        return self.now - timedelta(days=days) + timedelta(hours=hours)

    def name(self, uid: str) -> str:
        return self.people[uid].name

    def event(self, ref: str, kind: str, uid: str, t: datetime, note: Optional[str] = None, revision: int = 0,
              frm: Optional[str] = None, to: Optional[str] = None) -> None:
        self.s.add(HistoryEvent(idea_id=ref, revision=revision, kind=kind, actor=self.name(uid), actor_id=uid,
                                note=note, from_status=frm, to_status=to, created_at=t))

    # ------------------------------------------------------------------ problems
    def problems(self) -> None:
        from .problems import check_now_offline, next_problem_id
        for (key, uid, dept, days, title, statement, affected, freq, impact, evidence, supporters, val,
             status) in sorted(PROBLEMS, key=lambda r: -r[3]):  # ids follow filing order
            t = self.at(days)
            p = ProblemStatement(id=next_problem_id(self.s), title=title, department=dept, statement=statement,
                                 affected=affected, frequency=freq, impact=impact, evidence=evidence,
                                 submitter=self.name(uid), submitter_id=uid, supporters=supporters or None,
                                 created_at=t, updated_at=t)
            self.s.add(p)
            self.s.flush()
            check_now_offline(self.s, p)
            p.ai_check = {**(p.ai_check or {}), "at": (t + timedelta(minutes=1)).isoformat()}
            self.event(p.id, "problem_filed", uid, t, f"Problem statement filed for {dept} with evidence.")
            for n, sup in enumerate(supporters):
                self.event(p.id, "problem_support", sup, t + timedelta(hours=5 + n * 7),
                           "Said this problem affects them too.")
            if val:
                vid, vstatus, source, note, vdays = val
                vt = self.at(vdays)
                v = self.people[vid]
                self.s.add(ProblemValidation(problem_id=p.id, idea_id=None, revision=0, status=vstatus, source=source,
                                             note=note, actor_id=vid, actor_name=v.name,
                                             actor_role=", ".join(v.roles or []), created_at=vt))
                self.event(p.id, "validation", vid, vt,
                           f"Problem validation: {vstatus.replace('_', ' ')} ({source.replace('_', ' ')}). {note}")
                p.updated_at = vt
            self.prb[key] = p
            self.s.add(p)
        self.s.commit()

    # ------------------------------------------------------------------ ideas
    def ideas(self) -> None:
        from .routers.ideas import next_idea_id
        for key, uid, dept, days, itype, title, desc, impact, details, pkeys in sorted(IDEAS, key=lambda r: -r[3]):
            t = self.at(days)
            u = self.people[uid]
            boss = self.people.get(u.manager_id) if u.manager_id else None
            fields = dict(title=title, department=dept, description=desc, expected_impact=impact,
                          details=details, idea_type=itype)
            idea = Idea(id=next_idea_id(self.s), submitter=u.name, submitter_id=uid,
                        manager_id=boss.id if boss else None, created_at=t, updated_at=t,
                        visibility="sensitive" if key == "masking" else "normal", **fields)
            self.s.add(idea)
            self.s.add(IdeaRevision(idea_id=idea.id, revision=1, created_at=t, author=u.name, **fields))
            prbs = [self.prb[k] for k in pkeys]
            for p in prbs:
                self.s.add(IdeaProblem(idea_id=idea.id, problem_id=p.id, linked_by=u.name, linked_by_id=uid,
                                       created_at=t))
                self.event(p.id, "link", uid, t, f"Idea {idea.id} linked: {title}")
            note = (f"Sent to {boss.name} (reporting manager)." if boss else "No reporting manager set.") + \
                " Addresses problem statement(s) " + ", ".join(p.id for p in prbs) + "."
            if idea.visibility == "sensitive":
                note += " Sensitive: visible to the contributor and authorised reviewers only."
            self.event(idea.id, "submitted", uid, t, note, 1, None, Status.SUBMITTED)
            self.s.flush()
            self.idea[key] = idea
        self.s.commit()

    def assess(self) -> None:
        """Real offline assessment (current prompt, with linked problems and their validation), then backdated."""
        from .evaluation.service import create_pending, run_evaluation
        for key, idea in self.idea.items():
            ev = create_pending(self.s, idea, "offline")
            run_evaluation(self.engine, ev.id, "offline")
            self.s.expire_all()
            ev = self.s.get(type(ev), ev.id)
            t = idea.created_at + timedelta(minutes=2)
            ev.created_at, ev.completed_at = t, t
            self.s.add(ev)
            last = self.s.exec(select(HistoryEvent).where(HistoryEvent.idea_id == idea.id,
                                                          HistoryEvent.kind == "evaluated")
                               .order_by(HistoryEvent.id.desc())).first()
            if last:
                last.created_at = t
                self.s.add(last)
        self.s.commit()
        self.idea = {k: self.s.get(Idea, i.id) for k, i in self.idea.items()}

    # ------------------------------------------------------------------ workflow
    def triage(self, key: str, uid: str, days: float, investment: float, risk: str, sensitive: bool,
               depts: list[str]) -> dict:
        from .policy import active_policy, compute_route
        idea, t = self.idea[key], self.at(days)
        idea.participating_departments, idea.investment_inr = depts, investment
        idea.risk_level, idea.sensitive_data = risk, sensitive
        idea.routing_confirmed_by, idea.routing_confirmed_at, idea.reviewer = self.name(uid), t, self.name(uid)
        idea.route_policy_version = active_policy(self.s).version
        route = compute_route(self.s, idea)
        self.event(idea.id, "routing", uid, t,
                   f"Departments: {', '.join(depts)}; investment INR {investment:,.0f}; risk {risk}; sensitive data "
                   f"{sensitive}. Route: {route['label']} (policy v{route['policy_version']}).", 1)
        self.event(idea.id, "status_changed", uid, t, None, 1, idea.status, Status.UNDER_REVIEW)
        idea.status, idea.updated_at = Status.UNDER_REVIEW, t
        self.s.add(idea)
        return route

    def consult(self, key: str, area: str, dept: str, uid: str, days_assigned: float, days_done: float,
                recommendation: str, comments: str, assigned_by: str) -> None:
        idea = self.idea[key]
        self.s.add(ReviewAssignment(idea_id=idea.id, kind="sme", department=dept, sme_area=area,
                                    assigned_by=self.name(assigned_by), status="submitted",
                                    recommendation=recommendation, reviewer_id=uid, reviewer_name=self.name(uid),
                                    reviewed_revision=1, comments=comments, created_at=self.at(days_assigned),
                                    submitted_at=self.at(days_done)))
        self.event(idea.id, "review", uid, self.at(days_done),
                   f"{area} SME review: {recommendation.replace('_', ' ')}. {comments}", 1)

    def decide(self, key: str, uid: str, days: float, outcome: str, reason: str,
               endorsed_by: Optional[tuple[str, float]] = None) -> None:
        from .models import Evaluation as Ev
        from .policy import compute_route
        idea, t = self.idea[key], self.at(days)
        route = compute_route(self.s, idea)
        if endorsed_by:
            eid, edays = endorsed_by
            self.event(idea.id, "status_changed", eid, self.at(edays),
                       "Endorsed and sent to leadership: investment is above the company limit.", 1,
                       idea.status, Status.DECISION_PENDING)
            idea.status = Status.DECISION_PENDING
        ev = self.s.exec(select(Ev).where(Ev.idea_id == idea.id).order_by(Ev.id.desc())).first()
        self.s.add(Decision(idea_id=idea.id, revision=idea.revision, outcome=outcome, reason=reason, actor_id=uid,
                            actor_name=self.name(uid), policy_version=route["policy_version"], route=route["route"],
                            route_detail=route, ai_score=ev.weighted_score if ev else None, created_at=t))
        self.event(idea.id, "status_changed", uid, t,
                   f"{reason} [policy v{route['policy_version']}, {route['label']}]", 1, idea.status, outcome)
        idea.status, idea.updated_at = outcome, t
        self.s.add(idea)
        if outcome == Status.APPROVED:
            self.event(idea.id, "ownership", uid, t + timedelta(minutes=1),
                       f"{idea.submitter} (the submitter) owns the project and can now build a team and update its status.", 1)

    def move(self, keys: list[str], uid: str, days: float, to: str, note: str) -> None:
        for k in keys:
            idea = self.idea[k]
            self.event(idea.id, "status_changed", uid, self.at(days), note, 1, idea.status, to)
            idea.status, idea.updated_at = to, self.at(days)
            self.s.add(idea)

    def workflow(self) -> None:
        from .auth import grant
        # Staging: both ideas approved by the reporting manager (within the INR 50,000 limit), run as one initiative.
        self.triage("bot", "u-ravi", 69, 45000, "low", False, ["QA", "DevOps"])
        self.decide("bot", "u-ravi", 66, Status.APPROVED,
                    "Clear, validated problem and a small, reversible fix. Pilot with one squad first.")
        self.triage("lock", "u-ravi", 68, 40000, "medium", False, ["DevOps", "Dev"])
        self.decide("lock", "u-ravi", 66, Status.APPROVED,
                    "Approved together with the booking bot: same problem, delivered as one initiative.")
        # Rejected with feedback: does not solve the validated problem at a sensible cost.
        self.triage("tracker", "u-ravi", 64, 1500000, "high", False, ["Dev"])
        self.decide("tracker", "u-sunita", 61, Status.REJECTED,
                    "Rejected: building and maintaining our own tracker would cost far more than the licences, and "
                    "it does not fix staging clashes. The booking bot (already approved) covers the bookings need. "
                    "Thanks for raising it; licence savings can go to the yearly tools review.",
                    endorsed_by=("u-ravi", 63))
        # Migration checks: above the limit, endorsed by the DBA lead, approved by leadership.
        self.triage("migcheck", "u-lakshmi", 56, 80000, "medium", False, ["DBA", "Dev"])
        self.decide("migcheck", "u-sunita", 52, Status.APPROVED,
                    "Approved: three incidents last quarter justify it. Measure review time and hotfixes.",
                    endorsed_by=("u-lakshmi", 54))
        # PII masking: sensitive, security consult, leadership approval; now implemented and verified.
        masking = self.idea["masking"]
        for uid in ("u-farhan", "u-sunita", "u-sneha"):
            grant(self.s, masking.id, uid, "routed reviewer/approver")
        self.triage("masking", "u-anita", 102, 120000, "high", True, ["DBA", "Security"])
        self.consult("masking", "security", "Security", "u-farhan", 102, 99, "support_with_conditions",
                     "Mask all five PII field types and keep the masking job logs for 90 days.", "u-anita")
        self.decide("masking", "u-sunita", 97, Status.APPROVED,
                    "Approved: closes audit finding AUD-2026-14. Security conditions apply.")
        # Leave check: triaged, waiting for the reporting manager's decision (live demo step).
        self.triage("leavecheck", "u-nisha", 25, 30000, "low", False, ["PMO", "Finance"])
        # Fraud add-on: growth idea, finance consult, leadership approval; initiative in planning.
        self.triage("fraudaddon", "u-anita", 41, 600000, "medium", False, ["Product", "Sales"])
        self.consult("fraudaddon", "financial", "Finance", "u-kavya", 41, 38, "support_with_conditions",
                     "Revenue case holds if 3 insurers sign. Price the pilot so it covers model hosting.", "u-anita")
        self.decide("fraudaddon", "u-sunita", 35, Status.APPROVED,
                    "Approved for a paid pilot with 2-3 insurers. Go-to-market review at the first signed contract.")
        # WhatsApp alerts: manager asked for changes.
        self.triage("whatsapp", "u-sunita", 13, 45000, "low", False, ["Product"])
        self.decide("whatsapp", "u-sunita", 12, Status.NEEDS_REVISION,
                    "Good problem. Please add the WhatsApp Business messaging cost per store and name 2 customers "
                    "willing to pilot, then resubmit.")
        # One-page checkout: just submitted (no action yet). Leave check stays Under Review.
        self.s.commit()

    # ------------------------------------------------------------------ delivery
    def delivery(self) -> None:
        from delivery.models import (Direction, Health, ImpactMetric, Initiative, InitiativeOutcome, Measurement,
                                     MetricKind, Milestone, MilestoneStatus as S, ReviewEvent, StatusUpdate,
                                     Verification)
        from delivery.router import today
        td = today()
        d = lambda days: td - timedelta(days=days)  # noqa: E731  (days ago; negative = future)
        V, U = Verification.verified, Verification.unverified
        I = self.idea  # noqa: E741

        def initiative(*, ideas, owner, milestones, updates, metrics, outcomes=(), started=None, completed=None,
                       **kw):
            o = self.people[owner]
            i = Initiative(source_idea_ids=",".join(I[k].id for k in ideas), owner=o.name, owner_id=owner,
                           assigned_by=kw.pop("assigned_by"), started_at=self.at(started) if started else None,
                           completed_at=self.at(completed) if completed else None, **kw)
            i.milestones = [Milestone(title=a, owner=self.name(b), due_date=d(c), status=st,
                                      completed_on=d(c) if st == S.done else None) for a, b, c, st in milestones]
            i.updates = [StatusUpdate(on=d(c), author=self.name(a), health=h, note=n) for c, a, h, n in updates]
            i.health = i.updates[-1].health if i.updates else Health.not_started
            for n, (spec, points) in enumerate(metrics):
                vid = spec.get("verifier_id")
                m = ImpactMetric(is_primary=n == 0, verifier=self.name(vid) if vid else "",
                                 measurement_owner=o.name, **spec)
                m.measurements = [Measurement(on=d(c), value=v, period=per, evidence_ref=ev, note=note,
                                              reported_by=o.name, reported_by_id=owner, verification=ver,
                                              verified_by=self.name(vb) if vb else None, verified_by_id=vb,
                                              verified_at=self.at(c - 2) if vb else None,
                                              verification_note=vn)
                                  for c, v, per, ev, note, ver, vb, vn in points]
                i.metrics.append(m)
            i.outcomes = [InitiativeOutcome(**{k: v for k, v in oc.items() if k != "verified_days"},
                                            reported_by=o.name, reported_by_id=owner,
                                            verified_at=self.at(oc["verified_days"]) if oc.get("verified_by_id") else None)
                          for oc in outcomes]
            self.s.add(i)
            self.s.flush()
            for m in i.metrics:
                for ms in m.measurements:
                    self.s.add(ReviewEvent(initiative_id=i.id, subject="measurement", subject_id=ms.id,
                                           action="reported", evidence_ref=ms.evidence_ref, actor=o.name,
                                           actor_id=owner, at=datetime.combine(ms.on, datetime.min.time(), timezone.utc)))
                    if ms.verified_by_id:
                        self.s.add(ReviewEvent(initiative_id=i.id, subject="measurement", subject_id=ms.id,
                                               action="verify", comment=ms.verification_note or "",
                                               actor=ms.verified_by, actor_id=ms.verified_by_id, at=ms.verified_at))
                if m.target_approved_by:
                    self.s.add(ReviewEvent(initiative_id=i.id, subject="metric", subject_id=m.id,
                                           action="target_approve", comment=m.target_review_note or "",
                                           actor=m.target_approved_by, at=m.target_approved_at))
            for oc in i.outcomes:
                if oc.verified_by_id:
                    self.s.add(ReviewEvent(initiative_id=i.id, subject="outcome", subject_id=oc.id, action="verify",
                                           comment=oc.verification_note or "", actor=oc.verified_by,
                                           actor_id=oc.verified_by_id, at=oc.verified_at))
            return i

        def approved(by: str, days: float, note: str = "") -> dict:
            return dict(target_status="approved", target_approved_by=self.name(by), target_approved_at=self.at(days),
                        target_review_note=note)

        # 1. Staging coordination (two linked ideas, owned by the first submitter).
        initiative(
            ideas=["bot", "lock"], owner="u-priya", assigned_by="Ravi Kumar", started=62, stage="in_implementation",
            title="Staging coordination: booking bot and deploy lock",
            summary="Booking bot with idle auto-release plus a CI deploy lock and nightly teardown, delivered "
                    "together. Both original ideas and their contributors are credited.",
            business_objective="Stop QA and Dev blocking each other on shared staging and cut idle staging cost.",
            expected_outcome="Blocked testing under 1 hour per squad per week; no deploy collisions; staging bill down 25%.",
            contributors="Arjun Rao, Rahul Mehta", sponsor="Ravi Kumar (Engineering champion)",
            resource_note="1 QA engineer and 1 DevOps engineer at 50% for 10 weeks",
            start_date=d(62), target_date=d(-28), cost_per_hour=1000, initial_cost=85000, annual_maintenance=12000,
            milestones=[("Booking rules agreed with QA and Dev leads", "u-priya", 55, S.done),
                        ("Booking bot pilot with squad 1", "u-priya", 34, S.done),
                        ("Pipeline refuses deploys while a test run holds the server", "u-arjun", 12, S.done),
                        ("Nightly teardown of idle staging containers", "u-arjun", -6, S.in_progress),
                        ("Roll out to all 4 squads", "u-priya", -24, S.planned)],
            updates=[(55, "u-priya", Health.on_track, "Rules signed off: 2-hour blocks, auto-release after 30 idle minutes."),
                     (33, "u-priya", Health.on_track, "Squad 1 booked 31 slots in 3 weeks; zero overwritten runs."),
                     (11, "u-priya", Health.on_track, "Deploy lock live on all three servers. Teardown job in review."),
                     (2, "u-priya", Health.at_risk, "Teardown needs a cloud permission from IT; asked on the ticket.")],
            metrics=[
                (dict(name="Blocked testing time", unit="hours/week per squad", direction=Direction.decrease,
                      baseline=5, baseline_status="established", baseline_period="4-week average before the pilot",
                      evidence_ref="QA leads' blocked-time sheet (Sep 2026)", planned=1, target_period="per week",
                      target_date=d(-28), outcome_category="operational", drives_roi=True,
                      expected_outcome="Testers spend the time testing instead of re-running.",
                      measurement_method="Weekly sum of blocked time per squad from the booking bot log",
                      evidence_required="Booking-bot export for the week", verifier_id="u-ravi",
                      contributor_estimate="About 5 hours/week saved per squad (submitter's estimate)",
                      **approved("u-ravi", 60, "Matches the validated problem data.")),
                 [(30, 2.4, "Squad 1, week 3", "BOT-EXPORT-W3", "Pilot squad only.", V, "u-ravi",
                   "Checked against the bot export; matches."),
                  (5, 1.1, "Squad 1, week 7", "BOT-EXPORT-W7", "", U, None, None)]),
                (dict(name="Deploy collisions during test runs", unit="per month", direction=Direction.decrease,
                      baseline=6, baseline_status="established", baseline_period="September 2026",
                      evidence_ref="Deploy log export (Sep 2026)", planned=0, target_period="per month",
                      outcome_category="technical", measurement_method="Deploys that landed on a server during a test run",
                      evidence_required="Deploy log export", verifier_id="u-ravi",
                      **approved("u-ravi", 60)),
                 [(8, 0, "November 2026", "DEPLOY-LOG-NOV", "Lock live from 12 Nov.", V, "u-ravi",
                   "Deploy log shows no collisions after the lock went live.")]),
                (dict(name="Staging cloud cost", unit="INR/month", kind=MetricKind.financial,
                      direction=Direction.decrease, baseline=400000, baseline_status="established",
                      baseline_period="September 2026", evidence_ref="Cloud bill, staging cost centre (Sep 2026)",
                      planned=300000, target_period="per month", outcome_category="financial",
                      measurement_method="Monthly cloud bill for the staging cost centre only",
                      evidence_required="Cloud bill for the month", verifier_id="u-kavya",
                      **approved("u-sunita", 58, "Finance to verify against the bill.")),
                 [(9, 386000, "November 2026", "BILL-STG-NOV", "Teardown not live yet.", V, "u-kavya",
                   "Matches the staging line on the November bill.")]),
            ])

        # 2. Migration risk checks: working POC verified, measuring.
        initiative(
            ideas=["migcheck"], owner="u-sneha", assigned_by="Sunita Rao", started=48, stage="in_implementation",
            achievement_stage="working_poc",
            title="Automated risk checks on migration pull requests",
            summary="A PR check that flags locking ALTERs, missing indexes and missing rollbacks before DBA review.",
            business_objective="Catch risky migrations before production and shorten DBA review.",
            expected_outcome="No migration hotfixes; median review time down from 20 to 12 hours.",
            contributors="Rahul Mehta", sponsor="Lakshmi Rao (DBA lead)",
            resource_note="1 DBA at 60% and 1 developer at 30% for 8 weeks",
            start_date=d(48), target_date=d(-20), cost_per_hour=1200, initial_cost=80000, annual_maintenance=15000,
            milestones=[("Rule set for 18 risky migration patterns", "u-sneha", 36, S.done),
                        ("Replay on 40 past migration PRs", "u-sneha", 22, S.done),
                        ("Check runs on every migration PR in 2 repositories", "u-rahul", 4, S.done),
                        ("One month of review-time data", "u-sneha", -20, S.planned)],
            updates=[(35, "u-sneha", Health.on_track, "18 rules written from past incidents."),
                     (21, "u-sneha", Health.on_track, "Replay flagged 9 of the 11 known risky PRs."),
                     (3, "u-sneha", Health.on_track, "Live on 2 repositories; collecting review-time data.")],
            metrics=[
                (dict(name="Migration PR review time", unit="hours (median)", direction=Direction.decrease,
                      baseline=20, baseline_status="established", baseline_period="Q3 2026",
                      evidence_ref="Git host export, Q3 2026", planned=12, target_period="median per PR",
                      target_date=d(-20), outcome_category="operational",
                      measurement_method="Median hours from migration PR opened to DBA approval",
                      evidence_required="Git host export for the month", verifier_id="u-ravi",
                      **approved("u-lakshmi", 46)),
                 [(2, 15, "First 2 weeks live", "GIT-EXPORT-DEC-1", "Early data, 14 PRs.", U, None, None)]),
                (dict(name="Production hotfixes caused by migrations", unit="per quarter",
                      direction=Direction.decrease, baseline_status="established", baseline=3,
                      baseline_period="Q3 2026", evidence_ref="INC-2291, INC-2307, INC-2344",
                      planned=0, target_period="per quarter", outcome_category="technical",
                      measurement_method="Incidents with a migration as root cause", verifier_id="u-lakshmi",
                      target_status="provisional", target_review_note="Zero is ambitious; review after one quarter."),
                 []),
            ],
            outcomes=[dict(category="technical", title="Working POC: 9 of 11 known risky PRs flagged",
                           description="Replayed 40 past migration PRs. No production impact is claimed yet.",
                           evidence_ref="POC replay report", achievement_stage="working_poc", on=d(21),
                           status="verified", verified_by="Ravi Kumar", verified_by_id="u-ravi",
                           verification_note="Re-ran the replay on 10 PRs; same results.", verified_days=19)])

        # 3. PII masking: implemented, business impact verified.
        initiative(
            ideas=["masking"], owner="u-lakshmi", assigned_by="Sunita Rao", started=95, completed=14,
            stage="implemented", achievement_stage="impact_verified",
            title="Automatic PII masking for QA clones",
            summary="Masking built into the snapshot clone pipeline; the clone fails if masking fails.",
            business_objective="Keep customer personal data out of QA and close audit finding AUD-2026-14.",
            expected_outcome="100% of QA clones masked; refresh time under a day.",
            contributors="Sneha Kulkarni, Farhan Sheikh", sponsor="Sunita Rao (COO)",
            resource_note="1 DBA for 10 weeks; security review by Farhan Sheikh",
            start_date=d(95), target_date=d(14), cost_per_hour=1200, initial_cost=120000, annual_maintenance=20000,
            completion_note="All five PII field types masked on every clone since 20 Nov; manual scrub script retired.",
            milestones=[("Inventory of PII columns", "u-lakshmi", 80, S.done),
                        ("Masking step in the clone pipeline", "u-sneha", 45, S.done),
                        ("Audit re-check with Security", "u-farhan", 18, S.done),
                        ("Manual scrub script retired", "u-lakshmi", 14, S.done)],
            updates=[(44, "u-lakshmi", Health.on_track, "Masking covers 4 of 5 field types."),
                     (14, "u-lakshmi", Health.completed, "Audit re-check passed; finding closed.")],
            metrics=[
                (dict(name="QA clones fully masked", unit="%", direction=Direction.increase, baseline=35,
                      baseline_status="established", baseline_period="Aug-Sep 2026 (6 of 17 clones)",
                      evidence_ref="Refresh job logs, Aug-Sep 2026", planned=100, target_period="per month",
                      outcome_category="technical", measurement_method="Masked clones / all clones, from the job log",
                      evidence_required="Masking job log for the month", verifier_id="u-farhan",
                      **approved("u-sunita", 94)),
                 [(10, 100, "November 2026 (5 of 5 clones)", "MASK-LOG-NOV", "", V, "u-farhan",
                   "Checked all 5 clones myself; no PII found.")]),
                (dict(name="QA data refresh time", unit="hours", direction=Direction.decrease, baseline=48,
                      baseline_status="established", baseline_period="per refresh (Sep 2026)",
                      evidence_ref="Refresh job logs", planned=8, target_period="per refresh",
                      outcome_category="operational", measurement_method="Job log duration of the refresh",
                      verifier_id="u-ravi", **approved("u-sunita", 94)),
                 [(10, 6.5, "November 2026", "MASK-LOG-NOV", "", V, "u-ravi", "Job log confirms 6.5 hours.")]),
            ],
            outcomes=[dict(category="customer", title="Audit finding AUD-2026-14 closed",
                           description="Internal audit re-checked the QA databases and closed the finding.",
                           evidence_ref="Audit closure memo", achievement_stage="impact_verified", on=d(15),
                           status="verified", verified_by="Farhan Sheikh", verified_by_id="u-farhan",
                           verification_note="Closure memo seen; my spot check agrees.", verified_days=13)])

        # 4. Fraud add-on: planning, measurement plan in place, revenue starts at zero.
        initiative(
            ideas=["fraudaddon"], owner="u-karan", assigned_by="Sunita Rao", stage="planning",
            title="Fraud alert add-on for ClaimDesk",
            summary="Paid pilot with 2-3 insurers, then general availability.",
            business_objective="New subscription revenue from ClaimDesk insurers and stronger renewals.",
            expected_outcome="3 paying insurers within 6 months, about INR 12 lakh a year.",
            contributors="Isha Banerjee, Kavya Menon", sponsor="Sunita Rao (COO)",
            resource_note="2 developers and 1 data analyst for 12 weeks",
            start_date=d(-5), target_date=d(-180), initial_cost=600000, annual_maintenance=150000,
            milestones=[("Pilot terms agreed with 2 insurers", "u-isha", -20, S.in_progress),
                        ("Duplicate-claim detection MVP", "u-karan", -60, S.planned),
                        ("Pilot live with first insurer", "u-karan", -90, S.planned)],
            updates=[(3, "u-karan", Health.on_track, "Two insurers asked for pilot terms; pricing drafted with Finance.")],
            metrics=[
                (dict(name="Paying insurers", unit="insurers", direction=Direction.increase, baseline=0,
                      baseline_status="new_zero", baseline_note="New product: nobody pays for it yet.",
                      planned=3, target_period="by the target date", target_date=d(-180),
                      outcome_category="customer", measurement_method="Signed add-on contracts",
                      evidence_required="Signed contract or order form", verifier_id="u-kavya",
                      **approved("u-sunita", 34)),
                 []),
                (dict(name="Add-on annual recurring revenue", unit="INR/year", kind=MetricKind.financial,
                      direction=Direction.increase, baseline=0, baseline_status="new_zero",
                      baseline_note="New revenue line.", planned=1200000, target_period="per year",
                      target_date=d(-180), outcome_category="financial",
                      measurement_method="Sum of signed annual add-on subscriptions",
                      evidence_required="Invoices", verifier_id="u-kavya", target_status="proposed",
                      contributor_estimate="About INR 4 lakh per insurer per year (submitter's estimate)"),
                 []),
            ])

        # Idea statuses follow their initiatives.
        self.move(["bot", "lock"], "u-priya", 62, Status.IN_IMPLEMENTATION, "Implementation started.")
        self.move(["migcheck"], "u-sneha", 48, Status.IN_IMPLEMENTATION, "Implementation started.")
        self.move(["masking"], "u-lakshmi", 95, Status.IN_IMPLEMENTATION, "Implementation started.")
        self.move(["masking"], "u-lakshmi", 14, Status.IMPLEMENTED, "All milestones done; scrub script retired.")
        self.move(["masking"], "u-farhan", 9, Status.IMPACT_VERIFIED,
                  "Results verified independently: every clone masked, refresh 6.5 hours, audit finding closed.")
        self.s.commit()

    def links(self) -> None:
        try:
            from overlap.store import IdeaLink
        except ImportError:
            return
        self.s.add(IdeaLink(source_id=self.idea["bot"].id, target_id=self.idea["lock"].id, kind="related",
                            created_by="Ravi Kumar", confirmed_by="Ravi Kumar", relation="same_problem",
                            note="Same staging problem, complementary fixes; delivered as one initiative."))
        self.s.commit()


def _restore_people(session: Session) -> None:
    """Demo people (no password) get their fictional reporting lines and active status back."""
    from .seed import MANAGERS, USERS, seed_users
    seed_users(session)  # adds any missing demo person
    ids = {u[0] for u in USERS}
    for u in session.exec(select(User)).all():
        if u.id in ids and not u.password_hash:
            u.manager_id, u.is_active = MANAGERS.get(u.id), True
            session.add(u)
    session.commit()


def build(session: Session, engine) -> None:
    """Load the clean dataset into the (already wiped) demo tenant."""
    bind_tenant(session, DEMO_TENANT_ID)
    _restore_people(session)
    b = _Builder(session, engine)
    b.problems()
    b.ideas()
    b.assess()
    b.workflow()
    b.delivery()
    b.links()
