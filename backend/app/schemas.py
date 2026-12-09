"""Request/response bodies."""
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from .config import IDEA_TYPE_KEYS


class IdeaDetails(BaseModel):
    """Optional extra detail behind the 'more detail' toggle (PRD FR-02)."""
    problem: Optional[str] = Field(default=None, max_length=2000)
    solution: Optional[str] = Field(default=None, max_length=2000)
    affected_people: Optional[str] = Field(default=None, max_length=1000)
    evidence: Optional[str] = Field(default=None, max_length=2000)
    # Growth ideas (new products, revenue, product and client improvements)
    target_customer: Optional[str] = Field(default=None, max_length=1000)
    market_opportunity: Optional[str] = Field(default=None, max_length=2000)
    revenue_model: Optional[str] = Field(default=None, max_length=1000)


class IdeaIn(BaseModel):
    """Description is the only required field; title and department are optional (the title is
    derived and the department defaults to the contributor's own). Missing business estimates
    never block submission."""
    title: Optional[str] = Field(default=None, max_length=150)
    department: Optional[str] = Field(default=None, max_length=60)
    description: str = Field(min_length=10, max_length=5000)
    expected_impact: Optional[str] = Field(default="", max_length=2000)
    idea_type: Optional[str] = Field(default=None, description="config.IDEA_TYPES key; optional")
    details: Optional[IdeaDetails] = None
    visibility: Literal["normal", "sensitive"] = "normal"
    attachment_ids: List[str] = Field(default_factory=list, max_length=10)  # files uploaded via POST /api/files

    @field_validator("idea_type")
    @classmethod
    def _type(cls, v):
        if v in (None, ""):
            return None
        if v not in IDEA_TYPE_KEYS:
            raise ValueError(f"idea_type must be one of {IDEA_TYPE_KEYS}")
        return v


class IdeaRevise(IdeaIn):
    change_note: Optional[str] = Field(default=None, max_length=1000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class TransitionIn(BaseModel):
    to_status: str
    reason: Optional[str] = Field(default=None, max_length=4000)


class RoutingIn(BaseModel):
    """Reviewer-confirmed routing and policy inputs (PRD FR-09, FR-12)."""
    departments: List[str] = Field(min_length=1)
    sme_areas: List[Literal["security", "financial", "technical", "operational"]] = []
    # With a reporting manager: the departments (of those participating) asked for a consult review.
    consult_departments: List[str] = []
    company_wide: bool = False
    investment_inr: Optional[float] = Field(default=None, ge=0)
    risk_level: Optional[Literal["low", "medium", "high"]] = None
    sensitive_data: Optional[bool] = None
    note: Optional[str] = Field(default=None, max_length=1000)


class ReviewIn(BaseModel):
    recommendation: Literal["support", "support_with_conditions", "needs_revision", "do_not_support"]
    comments: str = Field(min_length=3, max_length=4000)
    blocking: bool = False


class EvaluateIn(BaseModel):
    provider: Optional[str] = None  # auto | gemini | anthropic | openai | offline
    model: Optional[str] = None
    revision: Optional[int] = None  # assess this revision explicitly (default: the current one)


class AISettingsIn(BaseModel):
    provider: str
    model: Optional[str] = None


class ProductItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)


class PriorityItem(BaseModel):
    id: Optional[str] = Field(default=None, pattern=r"^priority-\d\d$")
    label: str = Field(min_length=1, max_length=80)
    detail: Optional[str] = Field(default=None, max_length=300)

    @field_validator("id", mode="before")
    @classmethod
    def _blank_id_is_new(cls, v):
        return v or None  # a new priority arrives with an empty id; the server numbers it


class CompanyProfileIn(BaseModel):
    """Admin edit of the company context the AI judges ideas against. Creates a new version."""
    name: str = Field(min_length=1, max_length=120)
    industry: str = Field(min_length=1, max_length=120)
    about: str = Field(min_length=10, max_length=3000)
    domains: List[str] = Field(default_factory=list, max_length=20)
    products_services: List[ProductItem] = Field(default_factory=list, max_length=30)
    clients_markets: Optional[str] = Field(default=None, max_length=2000)
    strategic_priorities: List[PriorityItem] = Field(min_length=1, max_length=12)
    constraints: Optional[str] = Field(default=None, max_length=2000)
    note: Optional[str] = Field(default=None, max_length=500)


class PolicyIn(BaseModel):
    threshold_inr: float = Field(ge=0)
    note: Optional[str] = Field(default=None, max_length=500)


class IdeaSummary(BaseModel):
    id: str
    title: str
    department: str
    status: str
    revision: int
    submitter: str
    submitter_id: Optional[str] = None
    reviewer: Optional[str]
    visibility: Optional[str] = "normal"
    idea_type: Optional[str] = None
    suggested_idea_type: Optional[str] = None  # the AI's reading when the contributor did not choose
    participating_departments: Optional[list] = None
    created_at: datetime
    updated_at: datetime
    weighted_score: Optional[float] = None
    assessment_complete: Optional[bool] = None
    evaluation_status: Optional[str] = None
    category: Optional[str] = None
    clarity: Optional[str] = None
    route: Optional[str] = None
    my_action: Optional[str] = None  # triage | review | decide | revise | None


class RerouteIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
