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


class Verification(str, Enum):
    unverified = "unverified"
    verified = "verified"
    returned = "returned"


# ---------- Initiative: an approved idea (or linked ideas) in execution ----------
class InitiativeBase(SQLModel):
    title: str
    summary: str = ""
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
    assigned_by: Optional[str] = None
    completion_note: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)
    milestones: list["Milestone"] = Relationship(back_populates="initiative", cascade_delete=True)
    updates: list["StatusUpdate"] = Relationship(back_populates="initiative", cascade_delete=True)
    metrics: list["ImpactMetric"] = Relationship(back_populates="initiative", cascade_delete=True)


class InitiativeCreate(SQLModel):
    title: str
    summary: str = ""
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


class ImpactMetric(ImpactMetricBase, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True, nullable=False)  # owning tenant (company)
    # A target is provisional until an approver (department head or leadership, not the owner) approves it.
    target_approved_by: Optional[str] = None
    target_approved_at: Optional[datetime] = None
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
    accept: bool
    note: str = ""
