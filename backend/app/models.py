"""Database tables (PRD v2.0 logical records).

The employee's own words (title, department, description, expected_impact and the
optional extra details) are stored on the idea and snapshotted per revision; the
original is never overwritten. Routing inputs, reviews, decisions and audit events
are stored alongside, never mixed into the submission.

New columns are nullable so feature modules that insert ideas with plain SQL
(overlap merge) keep working.
"""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Column, LargeBinary, Text
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Status:
    SUBMITTED = "Submitted"
    UNDER_REVIEW = "Under Review"
    NEEDS_REVISION = "Needs Revision"
    DECISION_PENDING = "Decision Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"
    PARKED = "Parked"
    WITHDRAWN = "Withdrawn"
    IN_IMPLEMENTATION = "In Implementation"
    IMPLEMENTED = "Implemented"
    IMPACT_VERIFIED = "Impact Verified"
    CLOSED = "Closed"
    ALL = [SUBMITTED, UNDER_REVIEW, NEEDS_REVISION, DECISION_PENDING, APPROVED, REJECTED, PARKED,
           WITHDRAWN, IN_IMPLEMENTATION, IMPLEMENTED, IMPACT_VERIFIED, CLOSED]
    PRE_APPROVAL = [SUBMITTED, UNDER_REVIEW, NEEDS_REVISION, DECISION_PENDING, PARKED]
    POST_APPROVAL = [APPROVED, IN_IMPLEMENTATION, IMPLEMENTED, IMPACT_VERIFIED, CLOSED]


class Role:
    EMP = "EMP"   # employee
    REV = "REV"   # department champion / reviewer
    SME = "SME"   # specialist evaluator
    DEP = "DEP"   # department head
    LDR = "LDR"   # leadership
    OWN = "OWN"   # implementation owner
    ADM = "ADM"   # administrator (Company Admin of one tenant)
    PLT = "PLT"   # Innovexa platform admin: manages tenants, never sees tenant content
    LABELS = {EMP: "Employee", REV: "Reviewer", SME: "Specialist (SME)", DEP: "Department head",
              LDR: "Leadership", OWN: "Implementation owner", ADM: "Administrator",
              PLT: "Platform admin"}


class Tenant(SQLModel, table=True):
    """A customer company. Every business record carries tenant_id and is only ever read
    or written inside its own tenant (enforced server-side in app/tenancy.py)."""
    id: str = Field(primary_key=True)  # t-corvanta
    name: str
    status: str = "active"  # pending_setup | active | suspended (onboarding spec section 4/11)
    is_demo: bool = False  # demo tenants hold fictional data only and are labelled in the UI
    activated_at: Optional[datetime] = None
    activated_by: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class AuthSession(SQLModel, table=True):
    """Server-side sign-in session. Only the SHA-256 of the cookie token is stored."""
    token_hash: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    created_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime
    revoked_at: Optional[datetime] = None
    ip: Optional[str] = None
    user_agent: Optional[str] = None


class User(SQLModel, table=True):
    """Seeded fictional identity. Roles are resolved server-side from here, never from the client."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: str = Field(primary_key=True)  # u-rahul
    name: str
    department: str
    title: str = ""
    roles: list = Field(default_factory=list, sa_column=Column(JSON))
    sme_area: Optional[str] = None  # security | financial | technical | operational
    # Pilot sign-in (D-02). Demo identities have no email/password and can only be used in DEMO_MODE.
    email: Optional[str] = Field(default=None, unique=True, index=True)  # stored lower-case
    password_hash: Optional[str] = None
    is_active: bool = True  # False = suspended membership (history and authorship are kept)
    # Invitation: only the hash of the one-time link token is stored.
    invite_token_hash: Optional[str] = Field(default=None, index=True)
    invite_expires_at: Optional[datetime] = None
    invited_by: Optional[str] = None
    # Reporting manager (a person in the same company). They review and approve this person's ideas.
    manager_id: Optional[str] = Field(default=None, index=True)


class Idea(SQLModel, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    route_policy_version: Optional[int] = None  # policy version the route was confirmed under (D-03: changes only by explicit re-route)
    id: str = Field(primary_key=True)  # IDEA-001
    title: str
    department: str
    description: str = Field(sa_column=Column(Text, nullable=False))
    expected_impact: str = Field(sa_column=Column(Text, nullable=False))
    details: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # problem, solution, affected_people, evidence
    visibility: Optional[str] = Field(default="normal")  # normal | sensitive
    idea_type: Optional[str] = Field(default=None, index=True)  # config.IDEA_TYPES key; None = not stated
    status: str = Field(default=Status.SUBMITTED, index=True)
    revision: int = 1
    submitter: str = Field(index=True)  # display name(s); merged ideas list all contributors
    submitter_id: Optional[str] = Field(default=None, index=True)
    reviewer: Optional[str] = None  # triage reviewer (name)
    # The submitter's reporting manager when the idea was submitted: reviews and approves it (fallback: any Reviewer).
    manager_id: Optional[str] = Field(default=None, index=True)
    # Routing and policy inputs, confirmed by a human reviewer (PRD FR-09, FR-12).
    participating_departments: Optional[list] = Field(default=None, sa_column=Column(JSON))
    company_wide: Optional[bool] = None
    investment_inr: Optional[float] = None  # total anticipated implementation spend, not savings
    risk_level: Optional[str] = None  # low | medium | high
    sensitive_data: Optional[bool] = None  # security / privacy / compliance sensitive
    routing_confirmed_by: Optional[str] = None
    routing_confirmed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class IdeaRevision(SQLModel, table=True):
    """Snapshot of the submitter's fields for every revision (originals are preserved)."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: str = Field(index=True)
    revision: int
    title: str
    department: str
    description: str = Field(sa_column=Column(Text, nullable=False))
    expected_impact: str = Field(sa_column=Column(Text, nullable=False))
    details: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    idea_type: Optional[str] = None
    change_note: Optional[str] = None
    author: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class IdeaAccess(SQLModel, table=True):
    """Explicit grant to a sensitive idea (PRD record-level rules)."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: str = Field(index=True)
    user_id: str = Field(index=True)
    reason: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Evaluation(SQLModel, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: str = Field(index=True)
    revision: int
    status: str = "pending"  # pending | done | failed
    provider: Optional[str] = None  # engine that actually produced it
    model: Optional[str] = None
    requested_provider: Optional[str] = None
    rubric_version: Optional[str] = None
    prompt_version: Optional[str] = None
    profile_version: Optional[int] = None  # company profile version the assessment was judged against
    weighted_score: Optional[float] = None  # None when any criterion is Unknown ("Incomplete assessment")
    complete: Optional[bool] = None
    report: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    completed_at: Optional[datetime] = None
    # Assessment engine v2 (prompt-v5): the exact inputs a run used, so history stays auditable.
    revision_id: Optional[int] = None  # IdeaRevision.id of the snapshot that was assessed
    input_hash: Optional[str] = None  # sha256 over every input version (same hash = same inputs)
    input_manifest: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # versions + evidence sources used
    generation_settings: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # temperature, output mode...
    validation_status: Optional[str] = None  # valid | valid_with_warnings | fallback | failed
    validation_issues: Optional[list] = Field(default=None, sa_column=Column(JSON))  # [{level, code, message}]
    fallback: Optional[bool] = None  # True when the offline rubric replaced a failed or invalid AI response
    alignment_class: Optional[str] = None  # strong | moderate | weak | none | insufficient_context
    problem_status: Optional[str] = None  # not_validated | partially_validated | validated | disputed | not_required
    missing_criteria: Optional[list] = Field(default=None, sa_column=Column(JSON))  # criteria rated Unknown


class ReviewAssignment(SQLModel, table=True):
    """One department's (or specialist's) independent review of an idea (PRD FR-10)."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: str = Field(index=True)
    kind: str = "department"  # department | sme
    department: str  # department reviewed for; for SME reviews, the specialist area's department
    sme_area: Optional[str] = None
    required: bool = True
    status: str = "pending"  # pending | submitted | stale
    recommendation: Optional[str] = None  # support | support_with_conditions | needs_revision | do_not_support
    comments: Optional[str] = Field(default=None, sa_column=Column(Text))
    blocking: bool = False  # reviewer marks an unresolved mandatory blocker
    reviewer_id: Optional[str] = None
    reviewer_name: Optional[str] = None
    reviewed_revision: Optional[int] = None
    assigned_by: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    submitted_at: Optional[datetime] = None


class ApprovalPolicy(SQLModel, table=True):
    """Versioned approval rule. Only the newest version is active; old versions stay for history."""
    tenant_id: Optional[str] = Field(default=None, primary_key=True)  # owning tenant (company)
    version: int = Field(primary_key=True)
    threshold_inr: float
    note: Optional[str] = None
    created_by: str = "system"
    created_at: datetime = Field(default_factory=utcnow)


class CompanyProfile(SQLModel, table=True):
    """Versioned company context every evaluation is judged against (admin-editable).
    Only the newest version is active; each evaluation records the version it used."""
    tenant_id: Optional[str] = Field(default=None, primary_key=True)  # owning tenant (company)
    version: int = Field(primary_key=True)
    name: str
    industry: str
    about: str = Field(sa_column=Column(Text, nullable=False))
    domains: Optional[list] = Field(default=None, sa_column=Column(JSON))  # client industries / domains served
    products_services: Optional[list] = Field(default=None, sa_column=Column(JSON))  # [{name, description}]
    clients_markets: Optional[str] = Field(default=None, sa_column=Column(Text))
    strategic_priorities: Optional[list] = Field(default=None, sa_column=Column(JSON))  # [{id, label, detail}]
    constraints: Optional[str] = Field(default=None, sa_column=Column(Text))
    note: Optional[str] = None
    created_by: str = "system"
    created_at: datetime = Field(default_factory=utcnow)


class Decision(SQLModel, table=True):
    """Human decision with the policy version and route it was made under (PRD FR-13)."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: str = Field(index=True)
    revision: int
    outcome: str  # Approved | Rejected | Parked | Needs Revision
    reason: str = Field(sa_column=Column(Text, nullable=False))
    actor_id: str
    actor_name: str
    policy_version: int
    route: str  # department_head | leadership
    route_detail: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    ai_score: Optional[float] = None
    created_at: datetime = Field(default_factory=utcnow)


class Comment(SQLModel, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: str = Field(index=True)
    revision: int
    author: str
    author_id: Optional[str] = None
    role: str  # role label shown next to the comment
    body: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(default_factory=utcnow)


class HistoryEvent(SQLModel, table=True):
    """Audit trail (PRD FR-20): submissions, revisions, AI runs, routing, reviews, links,
    policy changes, decisions, ownership and verification."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: Optional[str] = Field(default=None, index=True)  # None for system events (policy changes)
    revision: int = 0
    kind: str  # submitted | revised | evaluated | status_changed | routing | review | decision | link |
    #            policy_changed | ownership | milestone | verification | access
    actor: str
    actor_id: Optional[str] = None
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    note: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


class AppSetting(SQLModel, table=True):
    """Small key/value store, e.g. the default AI provider chosen by an admin in the UI."""
    tenant_id: Optional[str] = Field(default=None, primary_key=True)  # owning tenant (company)
    key: str = Field(primary_key=True)
    value: Optional[str] = None


class Attachment(SQLModel, table=True):
    """An uploaded file: supporting documents on an idea, or company documents behind the profile.
    The original file is kept on disk (backend/uploads/<tenant>/<id>); only the extracted text is
    stored here so the AI can summarise it. Idea attachments follow the idea's visibility."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: str = Field(primary_key=True)  # att-<random>
    purpose: str = Field(default="idea", index=True)  # idea | company
    idea_id: Optional[str] = Field(default=None, index=True)  # set when the idea is submitted
    filename: str
    content_type: str = ""
    size: int = 0
    sha256: str = ""
    text: Optional[str] = Field(default=None, sa_column=Column(Text))  # extracted text (capped)
    text_chars: int = 0
    note: Optional[str] = None  # e.g. "Scanned PDF: no text found"
    uploaded_by: str = ""
    uploaded_by_id: Optional[str] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    # Assessment engine v2. Idea files: the revision they were attached in (None = before this was tracked).
    linked_revision: Optional[int] = None
    # Company documents: "context" (describes the company; default) or "evidence" (facts about real conditions:
    # surveys, KPIs, incidents...). Evidence starts "unverified"; only an administrator can mark it verified.
    evidence_kind: Optional[str] = None
    validation_status: Optional[str] = None  # unverified | verified | disputed
    verified_by: Optional[str] = None
    verified_at: Optional[datetime] = None


class ProblemValidation(SQLModel, table=True):
    """Validation evidence about an idea's problem, recorded by an authorised person (never by the AI).
    The latest record sets the idea's problem-validation status; it is not an approval or rejection."""
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    idea_id: str = Field(index=True)
    revision: int
    status: str  # not_validated | partially_validated | validated | disputed | not_required
    source: str = "other"  # hr | department_head | finance | security | engineering | customer | process_owner | pilot | measurement | other
    note: str = Field(sa_column=Column(Text, nullable=False))  # what was checked and found
    actor_id: str
    actor_name: str
    actor_role: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class FileBlob(SQLModel, table=True):
    """Original bytes of an uploaded file when FILE_STORE=db (hosting without a persistent disk).
    Keyed by "<tenant_id>/<attachment id>"; only ever read through the attachment that owns it,
    after that attachment's access check, so it carries no tenant_id column of its own."""
    key: str = Field(primary_key=True)
    data: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
