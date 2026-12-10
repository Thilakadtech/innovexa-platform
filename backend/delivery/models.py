"""Data model for implementation tracking and verified impact (PRD FR-15 to FR-19).

Ideas are referenced by their string id (e.g. "IDEA-005"). One initiative may carry
several linked ideas (the staging trio) but an idea belongs to at most one initiative,
so benefits are never double-counted.
"""
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Health(str, Enum):
    not_started = "not_started"
    on_track = "on_track"
    at_risk = "at_risk"
    blocked = "blocked"
    completed = "completed"


class MilestoneStatus(str, Enum):
    planned = "planned"
    in_progress = "in_progress"
    done = "done"


class MetricKind(str, Enum):
    financial = "financial"        # monetary measure (needs its own verified evidence)
    nonfinancial = "nonfinancial"  # hours (capacity), incidents, satisfaction, audit pass rate


class Direction(str, Enum):
    increase = "increase"  # higher is better
    decrease = "decrease"  # lower is better
    target = "target"      # hit a specific value (planned) or range (planned..target_max)


class Verification(str, Enum):
    unverified = "unverified"          # reported, awaiting independent verification
    verified = "verified"
    returned = "returned"              # returned to the owner for correction (owner reports a corrected value)
    rejected = "rejected"              # the verifier does not accept the result
    needs_evidence = "needs_evidence"  # the verifier asked for more evidence (owner adds it, then it is re-checked)


# Plain-string vocabularies (stored as strings, validated in the API) so no new database enum types are needed.
OUTCOME_CATEGORIES = {
    "financial": "Financial", "operational": "Operational", "customer": "Customer",
    "employee": "Employee", "technical": "Technical", "learning": "Learning and experimentation",
}
BASELINE_STATUSES = {
    "not_established": "Baseline not established",
    "measuring": "Baseline measurement in progress",
    "established": "Baseline established",
    "new_zero": "Baseline established (new metric, starts at zero)",
    "unavailable": "Baseline unavailable (reason recorded)",
}
TARGET_STATUSES = {"proposed": "Target proposed", "provisional": "Target provisional", "approved": "Target approved"}
# Innovation achievement stages: recognition of what was demonstrated, alongside (never replacing) the lifecycle.
ACHIEVEMENT_STAGES = {
    "validated_idea": "Validated idea", "working_poc": "Working POC", "pilot_completed": "Pilot completed",
    "implemented": "Implemented", "impact_verified": "Business impact verified",
}
ACHIEVEMENT_ORDER = list(ACHIEVEMENT_STAGES)


# ---------- Initiative: an approved idea (or linked ideas) in execution ----------
class InitiativeBase(SQLModel):
    title: str
    summary: str = ""
    business_objective: str = ""  # what the company wants from this initiative (measurement plan)
    expected_outcome: str = ""
    source_idea_ids: str = Field(description="Comma-separated idea ids, e.g. 'IDEA-001,IDEA-002'")
    owner: str = ""  # lead owner display name (set from owner_id)
    owner_id: Optional[str] = None
    contributors: str = ""  # comma-separated names
    resource_note: str = ""  # resource commitment note
    sponsor: str = ""
    start_date: Optional[date] = None
    target_date: Optional[date] = None
    # ROI scenario assumptions (labelled scenario values, never part of verified totals)
    cost_per_hour: float = 0
    initial_cost: float = 0
    annual_maintenance: float = 0
    working_weeks: int = 52


class Initiative(InitiativeBase, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    health: Health = Health.not_started
    stage: str = "planning"  # planning | in_implementation | implemented
    # Highest innovation achievement stage confirmed by an independent reviewer (None = none confirmed yet).
    achievement_stage: Optional[str] = None
    assigned_by: Optional[str] = None
    completion_note: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)
    milestones: list["Milestone"] = Relationship(back_populates="initiative", cascade_delete=True)
    updates: list["StatusUpdate"] = Relationship(back_populates="initiative", cascade_delete=True)
    metrics: list["ImpactMetric"] = Relationship(back_populates="initiative", cascade_delete=True)
    outcomes: list["InitiativeOutcome"] = Relationship(back_populates="initiative", cascade_delete=True)


class InitiativeCreate(SQLModel):
    title: str
    summary: str = ""
    business_objective: str = ""
    expected_outcome: str = ""
    source_idea_ids: str
    owner_id: str
    contributors: str = ""
    resource_note: str = ""
    sponsor: str = ""
    start_date: Optional[date] = None
    target_date: Optional[date] = None
    cost_per_hour: float = 0
    initial_cost: float = 0
    annual_maintenance: float = 0
    working_weeks: int = 52


class InitiativeUpdate(SQLModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    business_objective: Optional[str] = None
    expected_outcome: Optional[str] = None
    owner_id: Optional[str] = None  # reassignment: authorised approver only
    contributors: Optional[str] = None
    resource_note: Optional[str] = None
    sponsor: Optional[str] = None
    start_date: Optional[date] = None
    target_date: Optional[date] = None
    cost_per_hour: Optional[float] = None
    initial_cost: Optional[float] = None
    annual_maintenance: Optional[float] = None
    working_weeks: Optional[int] = None


class CompleteIn(SQLModel):
    note: str = Field(min_length=3)


# ---------- Milestones ----------
class MilestoneBase(SQLModel):
    title: str
    owner: str = ""
    due_date: date
    status: MilestoneStatus = MilestoneStatus.planned
    completed_on: Optional[date] = None


class Milestone(MilestoneBase, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    initiative_id: int = Field(foreign_key="initiative.id", ondelete="CASCADE")
    initiative: Optional[Initiative] = Relationship(back_populates="milestones")


class MilestoneCreate(MilestoneBase):
    pass


class MilestonePatch(SQLModel):
    title: Optional[str] = None
    owner: Optional[str] = None
    due_date: Optional[date] = None
    status: Optional[MilestoneStatus] = None
    completed_on: Optional[date] = None


# ---------- Status updates (the delivery log: progress and blockers) ----------
class StatusUpdateBase(SQLModel):
    health: Health
    note: str
    on: date = Field(default_factory=lambda: utcnow().date())


class StatusUpdate(StatusUpdateBase, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    author: str = ""
    initiative_id: int = Field(foreign_key="initiative.id", ondelete="CASCADE")
    initiative: Optional[Initiative] = Relationship(back_populates="updates")


class StatusUpdateCreate(StatusUpdateBase):
    author: Optional[str] = None  # ignored: the signed-in owner is recorded


# ---------- Benefits: baseline, agreed target and actuals (PRD section 7) ----------
class ImpactMetricBase(SQLModel):
    name: str
    unit: str
    kind: MetricKind = MetricKind.nonfinancial
    direction: Direction = Direction.increase
    baseline: Optional[float] = None
    baseline_period: str = ""  # e.g. "per month (Oct 2026)"
    baseline_unavailable_reason: Optional[str] = None
    planned: float  # agreed target value
    target_period: str = ""
    contributor_estimate: str = ""  # contributor's claim, kept separate and unverified
    ai_projection: str = ""  # optional AI projection, kept separate
    planned_source: str = "Agreed with the approver"
    evidence_ref: str = ""  # baseline evidence, e.g. fictional log E-005-A
    assumptions: str = ""
    recurring: bool = True
    measurement_owner: str = ""
    drives_roi: bool = False  # hours metric used ONLY for the labelled ROI scenario
    # Measurement plan (kickoff)
    outcome_category: str = "operational"  # see OUTCOME_CATEGORIES
    expected_outcome: str = ""
    measurement_method: str = ""
    evidence_required: str = ""
    target_max: Optional[float] = None  # upper bound when direction == target and the target is a range
    target_date: Optional[date] = None  # when the target should be achieved
    verifier_id: Optional[str] = None   # responsible verifier (must be independent of the owner)
    is_primary: bool = False
    # Baseline: None status on old rows is derived (value -> established, reason -> unavailable)
    baseline_status: Optional[str] = None
    baseline_task: str = ""  # how the baseline will be measured when it does not exist yet
    baseline_note: str = ""  # e.g. why zero is a real baseline for a new metric
    baseline_task_due: Optional[date] = None


class ImpactMetric(ImpactMetricBase, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    # A target is provisional until an approver (department head or leadership, not the owner) approves it.
    target_approved_by: Optional[str] = None
    target_approved_at: Optional[datetime] = None
    # proposed (owner) -> provisional (reviewer accepted it while data is missing) -> approved (committed)
    target_status: Optional[str] = None  # None on old rows: approved if target_approved_by else proposed
    target_review_note: Optional[str] = None
    verifier: str = ""
    id: Optional[int] = Field(default=None, primary_key=True)
    initiative_id: int = Field(foreign_key="initiative.id", ondelete="CASCADE")
    initiative: Optional[Initiative] = Relationship(back_populates="metrics")
    measurements: list["Measurement"] = Relationship(back_populates="metric", cascade_delete=True)


class ImpactMetricCreate(ImpactMetricBase):
    pass


class MeasurementBase(SQLModel):
    on: date
    value: float
    period: str = ""  # comparable period, e.g. "Nov 2026"
    evidence_ref: str = ""
    note: str = ""


class Measurement(MeasurementBase, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    id: Optional[int] = Field(default=None, primary_key=True)
    metric_id: int = Field(foreign_key="impactmetric.id", ondelete="CASCADE")
    metric: Optional[ImpactMetric] = Relationship(back_populates="measurements")
    reported_by: str = ""
    reported_by_id: Optional[str] = None
    verification: Verification = Verification.unverified
    verified_by: Optional[str] = None
    verified_by_id: Optional[str] = None
    verified_at: Optional[datetime] = None
    verification_note: Optional[str] = None


class MeasurementCreate(MeasurementBase):
    pass


class VerifyIn(SQLModel):
    accept: Optional[bool] = None  # legacy: true = verify, false = return for correction
    decision: Optional[str] = None  # verify | reject | request_evidence | return
    note: str = ""


class BaselineIn(SQLModel):
    """Record or change how the baseline is established (spec: never invent a baseline)."""
    status: str  # established | new_zero | measuring | unavailable | not_established
    value: Optional[float] = None
    period: str = ""
    evidence_ref: str = ""
    reason: str = ""      # unavailable: why; new_zero: why the metric did not exist before
    task: str = ""        # measuring: the baseline measurement task
    task_due: Optional[date] = None


class TargetReviewIn(SQLModel):
    decision: str = "approve"  # approve | provisional
    note: str = ""


class EvidenceIn(SQLModel):
    evidence_ref: str = Field(min_length=2)
    note: str = ""


class MetricPatch(SQLModel):
    """Owner edits the plan; a changed target or method goes back to 'proposed'."""
    name: Optional[str] = None
    unit: Optional[str] = None
    direction: Optional[Direction] = None
    planned: Optional[float] = None
    target_max: Optional[float] = None
    target_period: Optional[str] = None
    target_date: Optional[date] = None
    outcome_category: Optional[str] = None
    expected_outcome: Optional[str] = None
    measurement_method: Optional[str] = None
    evidence_required: Optional[str] = None
    verifier_id: Optional[str] = None
    is_primary: Optional[bool] = None
    assumptions: Optional[str] = None


# ---------- Non-metric outcomes: POCs, feasibility, learning (recognised without financial claims) ----------
class InitiativeOutcomeBase(SQLModel):
    category: str = "technical"  # OUTCOME_CATEGORIES
    title: str
    description: str = ""
    evidence_ref: str = ""
    achievement_stage: Optional[str] = None  # claims this achievement stage once verified (ACHIEVEMENT_STAGES)
    on: date = Field(default_factory=lambda: utcnow().date())


class InitiativeOutcome(InitiativeOutcomeBase, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)
    id: Optional[int] = Field(default=None, primary_key=True)
    initiative_id: int = Field(foreign_key="initiative.id", ondelete="CASCADE")
    initiative: Optional[Initiative] = Relationship(back_populates="outcomes")
    status: str = "unverified"  # Verification values
    reported_by: str = ""
    reported_by_id: Optional[str] = None
    verified_by: Optional[str] = None
    verified_by_id: Optional[str] = None
    verified_at: Optional[datetime] = None
    verification_note: Optional[str] = None


class InitiativeOutcomeCreate(InitiativeOutcomeBase):
    pass


# ---------- Review history: every verification / target / baseline decision is appended, never overwritten ----------
class ReviewEvent(SQLModel, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)
    id: Optional[int] = Field(default=None, primary_key=True)
    initiative_id: int = Field(index=True)
    subject: str  # measurement | outcome | metric
    subject_id: int = Field(index=True)
    action: str   # reported | verify | reject | request_evidence | return | evidence_added | baseline | target_* ...
    comment: str = ""
    evidence_ref: str = ""
    actor: str = ""
    actor_id: Optional[str] = None
    at: datetime = Field(default_factory=utcnow)
