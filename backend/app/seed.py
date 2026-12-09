"""Fictional demo data (PRD section 9: the eight organizer ideas plus clearly labelled
synthetic users, policy, company profile and evidence). No real employee, company or client data.

IDEA-009..011 are our own synthetic growth ideas (not from the organizers): a new product,
an improvement to a client's product and an improvement to our own product. They start
Submitted in every mode.

SEED_MODE=demo  : 001-003 (linked trio) and 004 In Implementation, 007 Implemented with actuals
                  waiting for independent verification, 006 Under Review (T06 delegated approval),
                  005 and 008 Submitted (live C3/C4/C5 journey).
SEED_MODE=fresh : all sample ideas start as Submitted (users and policy are still seeded).
SEED_MODE=none  : users and policy only.
"""
from datetime import timedelta

from sqlmodel import Session, select

from .auth import grant
from .evaluation.providers import PROVIDERS
from .evaluation.service import idea_fields, score_note, store_report
from .models import (Decision, Evaluation, HistoryEvent, Idea, IdeaRevision, ReviewAssignment, Role, Status, Tenant,
                     User, utcnow)
from .tenancy import bind_tenant
from .company import active_profile, as_dict
from .config import AI_ACTOR, DEMO_TENANT_ID
from .policy import active_policy, compute_route

E, R, S_, D, L, O, A = Role.EMP, Role.REV, Role.SME, Role.DEP, Role.LDR, Role.OWN, Role.ADM
# (id, name, department, title, roles, sme_area). All invented.
USERS = [
    ("u-priya", "Priya Nair", "QA", "QA engineer", [E], None),
    ("u-rahul", "Rahul Mehta", "Dev", "Software developer", [E], None),
    ("u-arjun", "Arjun Rao", "DevOps", "DevOps engineer", [E], None),
    ("u-sneha", "Sneha Kulkarni", "DBA", "Database administrator", [E], None),
    ("u-vikram", "Vikram Shah", "PMO", "Project manager", [E], None),
    ("u-meera", "Meera Iyer", "Admin", "Office administrator", [E], None),
    ("u-anita", "Anita Desai", "PMO", "Innovation champion (triage)", [E, R], None),
    ("u-kavya", "Kavya Menon", "Finance", "Finance business partner", [E, R, S_], "financial"),
    ("u-farhan", "Farhan Sheikh", "Security", "Security & privacy specialist", [E, R, S_], "security"),
    ("u-ravi", "Ravi Kumar", "Dev", "Engineering champion", [E, R, O], None),
    ("u-lakshmi", "Lakshmi Rao", "DBA", "DBA lead", [E, R, D, O], None),
    ("u-leela", "Leela Pillai", "Admin", "Facilities coordinator", [E, R], None),
    ("u-nisha", "Nisha Verma", "PMO", "Head of PMO", [E, D], None),
    ("u-deepak", "Deepak Joshi", "Admin", "Head of Admin & Facilities", [E, D], None),
    ("u-sunita", "Sunita Rao", "Leadership", "COO (leadership)", [E, L], None),
    ("u-karan", "Karan Malhotra", "Product", "Product manager, ClaimDesk and ShopLens", [E], None),
    ("u-isha", "Isha Banerjee", "Sales", "Account manager, retail clients", [E], None),
    ("u-anika", "Anika Rao", "DevOps", "Implementation owner", [E, O], None),
    ("u-neha", "Neha Joshi", "PMO", "Implementation owner", [E, O], None),
    ("u-omar", "Omar Siddiqui", "IT Admin", "Platform administrator", [A], None),
]

SAMPLE_IDEAS = [
    ("IDEA-001", "Automated QA Environment Booking Bot", "QA",
     "A Slack bot that lets QA engineers reserve staging servers in 2-hour blocks and auto-releases them if idle, preventing accidental overwrites during regression runs.",
     "Saves ~5 hours/week of blocked testing across 4 squads.", "u-priya"),
    ("IDEA-002", "Shared Staging Server Scheduler in Teams", "Dev",
     "Build a calendar booking tool inside Microsoft Teams so developers and testers can lock test environments before deploying branches and avoid clashing.",
     "Eliminates deployment collisions before release sign-off.", "u-rahul"),
    ("IDEA-003", "Smart Staging Lock & Auto-Teardown", "DevOps",
     "Integrate CI/CD pipelines with a lightweight lock manager that blocks deployments to staging if active automated tests are running, and spins down idle containers at night.",
     "Cuts cloud staging costs by 25% and stops mid-test deployment failures.", "u-arjun"),
    ("IDEA-004", "AI-Assisted Database Migration Reviewer", "DBA",
     "Scan SQL migration scripts in pull requests to flag missing indexes, table-locking ALTER statements, and rollback risks before DBA approval.",
     "Reduces production hotfixes and speeds up PR review turnaround by 40%.", "u-sneha"),
    ("IDEA-005", "One-Click Client Holiday & Leave Sync", "PMO",
     "Parse outgoing OOO emails and calendar invites to flag mismatches between internal HRMS leave records and client billing sheets before month-end invoicing.",
     "Prevents invoice disputes and saves 12 hours/month for Finance.", "u-vikram"),
    ("IDEA-006", "Free Coffee Machine on 3rd Floor", "Admin",
     "Install an espresso machine near the east wing pantry so people don't have to walk downstairs.",
     "Better employee mood.", "u-meera"),
    ("IDEA-007", "Automated PII Masking for Lower Environments", "DBA",
     "An automated data-sanitization pipeline that masks customer emails, phone numbers, and PAN/Aadhaar fields whenever production snapshots are cloned to QA.",
     "100% compliance with data privacy audits and faster QA data refresh.", "u-sneha"),
    ("IDEA-008", "App Idea", "Dev",
     "We should use AI to write unit tests automatically for old code.",
     "Faster coding.", "u-rahul"),
    # Synthetic growth ideas (ours, fictional): new product, client product, our product.
    ("IDEA-009", "Fraud Alert Add-on for ClaimDesk", "Product",
     "Package a duplicate-claim and fraud-pattern alert module as a paid add-on for ClaimDesk, reusing our claims "
     "data model and the existing cloud platform. Insurers get a daily list of suspicious claims to check.",
     "3 of our 6 ClaimDesk insurers asked for fraud checks; a subscription of about INR 4 lakh per insurer per year.",
     "u-karan"),
    ("IDEA-010", "Faster Checkout in a Retail Client's Mobile App", "Sales",
     "Our retail client's mobile app loses shoppers at checkout. Offer to rebuild their checkout as one page with "
     "saved addresses and UPI autofill, as a change request on the app we already build for them.",
     "Client reports 68% cart abandonment; a 10% drop would add sales for them and protect our account renewal.",
     "u-isha"),
    ("IDEA-011", "Low-Stock WhatsApp Alerts in ShopLens", "Product",
     "Add WhatsApp alerts to ShopLens so store managers hear when fast-moving items are about to run out, using "
     "the stock data ShopLens already collects. Our product customers keep asking for mobile alerts.",
     "Retain ShopLens customers at renewal; 9 of 14 retailers requested mobile alerts in support tickets.",
     "u-karan"),
]
# Idea type per sample (the organizer ideas are internal improvements; 009-011 are growth ideas).
SAMPLE_TYPES = {"IDEA-009": "new_product", "IDEA-010": "client_improvement", "IDEA-011": "product_improvement"}
# GUESS: IDEA-007 is marked sensitive (security/privacy content) to demonstrate restricted visibility (T08).
SENSITIVE = {"IDEA-007"}

# Demo routing (reviewer-confirmed inputs). Investment figures are invented.
DEMO_ROUTING = {
    "IDEA-001": (["QA", "Dev", "DevOps"], 50000, "medium", False),
    "IDEA-002": (["QA", "Dev", "DevOps"], 50000, "medium", False),
    "IDEA-003": (["QA", "Dev", "DevOps"], 50000, "medium", False),
    "IDEA-004": (["DBA"], 80000, "medium", False),
    "IDEA-007": (["DBA", "Security"], 120000, "high", True),
    "IDEA-006": (["Admin"], 35000, "low", False),
}
DEMO_REVIEWERS = {"QA": "Ravi Kumar", "Dev": "Ravi Kumar", "DevOps": "Ravi Kumar", "DBA": "Lakshmi Rao",
                  "Security": "Farhan Sheikh"}
DEMO_STATUS = {"IDEA-001": Status.IN_IMPLEMENTATION, "IDEA-002": Status.IN_IMPLEMENTATION,
               "IDEA-003": Status.IN_IMPLEMENTATION, "IDEA-004": Status.IN_IMPLEMENTATION,
               "IDEA-007": Status.IMPLEMENTED}
TRIAGE, APPROVER = "Anita Desai", ("u-sunita", "Sunita Rao")


# Fictional reporting lines: each manager reviews and approves their people's ideas within the budget limit.
MANAGERS = {
    "u-priya": "u-ravi", "u-rahul": "u-ravi", "u-arjun": "u-ravi", "u-anika": "u-ravi",
    "u-sneha": "u-lakshmi",
    "u-vikram": "u-nisha", "u-anita": "u-nisha", "u-neha": "u-nisha",
    "u-meera": "u-deepak", "u-leela": "u-deepak",
    **{u: "u-sunita" for u in ("u-kavya", "u-farhan", "u-karan", "u-isha", "u-nisha", "u-deepak", "u-lakshmi", "u-ravi")},
}


def seed_users(session: Session) -> None:
    backfill = not session.exec(select(User).where(User.manager_id != None)).first()  # noqa: E711
    for uid, name, dept, title, roles, area in USERS:
        u = session.get(User, uid)
        if not u:
            session.add(User(id=uid, name=name, department=dept, title=title, roles=roles, sme_area=area,
                             manager_id=MANAGERS.get(uid)))
        elif backfill and u.manager_id is None and uid in MANAGERS and not u.password_hash:
            u.manager_id = MANAGERS[uid]  # existing demo databases get the reporting lines once
            session.add(u)
    session.commit()
    active_policy(session)
    active_profile(session)


# The demo tenant: a fictional company, clearly labelled, holding all sample data.
DEMO_TENANT_NAME = "Corvanta Technologies (fictional demo)"


def ensure_demo_tenant(session: Session) -> None:
    if not session.get(Tenant, DEMO_TENANT_ID):
        session.add(Tenant(id=DEMO_TENANT_ID, name=DEMO_TENANT_NAME, is_demo=True))
        session.commit()
    bind_tenant(session, DEMO_TENANT_ID)


def ensure_platform(session: Session, demo_identity: bool) -> None:
    """Innovexa's operator workspace (always present). In DEMO_MODE it also gets a password-less demo
    platform admin so tenant creation can be tried from the demo picker."""
    from .config import PLATFORM_TENANT_ID
    if not session.get(Tenant, PLATFORM_TENANT_ID):
        session.add(Tenant(id=PLATFORM_TENANT_ID, name="Innovexa platform", is_demo=False))
        session.commit()
    if demo_identity and not session.get(User, "u-platform-demo", execution_options={"skip_tenant": True}):
        bind_tenant(session, PLATFORM_TENANT_ID)
        session.add(User(id="u-platform-demo", name="Platform Admin (demo)", department="IT Admin",
                         title="Innovexa operator", roles=[Role.PLT]))
        session.commit()


def seed(session: Session, mode: str) -> bool:
    """Returns True if sample ideas were inserted. Everything goes into the demo tenant."""
    ensure_demo_tenant(session)
    seed_users(session)
    if mode == "none" or session.exec(select(Idea)).first():
        return False
    names = {u[0]: u[1] for u in USERS}
    offline = PROVIDERS["offline"]
    profile = as_dict(active_profile(session))
    base = utcnow() - timedelta(days=60)
    for n, (iid, title, dept, desc, impact, uid) in enumerate(SAMPLE_IDEAS):
        t = base + timedelta(days=n, hours=n)
        fields = dict(title=title, department=dept, description=desc, expected_impact=impact,
                      idea_type=SAMPLE_TYPES.get(iid, "internal_improvement"))
        idea = Idea(id=iid, submitter=names[uid], submitter_id=uid, created_at=t, updated_at=t,
                    visibility="sensitive" if iid in SENSITIVE else "normal", **fields)
        session.add(idea)
        session.add(IdeaRevision(idea_id=iid, revision=1, created_at=t, author=names[uid], **fields))
        session.add(HistoryEvent(idea_id=iid, revision=1, kind="submitted", actor=names[uid], actor_id=uid,
                                 to_status=Status.SUBMITTED, created_at=t))
        if iid in SENSITIVE:
            grant(session, iid, "u-anita", "triage reviewer")
        # Offline rubric so the demo works without an API key (labelled as such in the UI).
        ev = Evaluation(idea_id=iid, revision=1, status="done", provider="offline", model=offline.model(),
                        requested_provider="offline", rubric_version="rubric-v1", prompt_version="prompt-v3",
                        created_at=t, completed_at=t)
        store_report(ev, offline.evaluate(idea_fields(idea, profile)), profile)
        session.add(ev)
        session.add(HistoryEvent(idea_id=iid, revision=1, kind="evaluated", actor=AI_ACTOR,
                                 note=score_note(ev), created_at=t))
        if mode == "demo" and iid in DEMO_ROUTING:
            _demo_review(session, idea, t)
    session.commit()
    return True


def _demo_review(session: Session, idea: Idea, t) -> None:
    depts, inv, risk, sens = DEMO_ROUTING[idea.id]
    idea.participating_departments, idea.investment_inr, idea.risk_level, idea.sensitive_data = depts, inv, risk, sens
    idea.routing_confirmed_by, idea.routing_confirmed_at, idea.reviewer = TRIAGE, t + timedelta(days=1), TRIAGE
    idea.route_policy_version = active_policy(session).version  # routed under the policy in force (D-03)
    route = compute_route(session, idea)
    t1, t2, t3 = t + timedelta(days=1), t + timedelta(days=4), t + timedelta(days=6)
    session.add(HistoryEvent(idea_id=idea.id, revision=1, kind="routing", actor=TRIAGE, actor_id="u-anita",
                             created_at=t1, note=f"Departments: {', '.join(depts)}; investment INR {inv:,}; risk {risk}; "
                                                 f"sensitive data {sens}. Route: {route['label']} (policy v1). (demo seed)"))
    session.add(HistoryEvent(idea_id=idea.id, revision=1, kind="status_changed", actor=TRIAGE, actor_id="u-anita",
                             from_status=Status.SUBMITTED, to_status=Status.UNDER_REVIEW, created_at=t1))
    if idea.id == "IDEA-006":  # stays Under Review: the Admin review is the live T06 step
        session.add(ReviewAssignment(idea_id=idea.id, department="Admin", assigned_by=TRIAGE, created_at=t1))
        idea.status = Status.UNDER_REVIEW
        return
    for d in depts:
        session.add(ReviewAssignment(idea_id=idea.id, department=d, assigned_by=TRIAGE, status="submitted",
                                     recommendation="support", reviewer_name=DEMO_REVIEWERS[d], reviewed_revision=1,
                                     comments="Supports a limited pilot (demo seed).", created_at=t1, submitted_at=t2))
    if route["sme_required"]:
        session.add(ReviewAssignment(idea_id=idea.id, kind="sme", department="Security", sme_area="security",
                                     assigned_by=TRIAGE, status="submitted", recommendation="support_with_conditions",
                                     reviewer_id="u-farhan", reviewer_name="Farhan Sheikh", reviewed_revision=1,
                                     comments="Masking must cover all PII fields; audit log retention 90 days (demo seed).",
                                     created_at=t1, submitted_at=t2))
    for uid in ("u-farhan", "u-lakshmi", "u-sunita", "u-kavya") if idea.visibility == "sensitive" else ():
        grant(session, idea.id, uid, "routed reviewer/approver (demo seed)")
    reason = "Approved for a limited pilot (demo seed data)."
    session.add(HistoryEvent(idea_id=idea.id, revision=1, kind="status_changed", actor=TRIAGE, actor_id="u-anita",
                             from_status=Status.UNDER_REVIEW, to_status=Status.DECISION_PENDING, created_at=t2))
    session.add(Decision(idea_id=idea.id, revision=1, outcome=Status.APPROVED, reason=reason, actor_id=APPROVER[0],
                         actor_name=APPROVER[1], policy_version=route["policy_version"], route=route["route"],
                         route_detail=route, created_at=t3))
    session.add(HistoryEvent(idea_id=idea.id, revision=1, kind="status_changed", actor=APPROVER[1], actor_id=APPROVER[0],
                             from_status=Status.DECISION_PENDING, to_status=Status.APPROVED, created_at=t3,
                             note=f"{reason} [policy v{route['policy_version']}, {route['label']}]"))
    idea.status, idea.updated_at = DEMO_STATUS.get(idea.id, Status.APPROVED), t3
