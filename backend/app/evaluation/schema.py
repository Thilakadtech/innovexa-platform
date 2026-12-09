"""The structured assessment every AI provider must return (PRD section 5).

Ratings are 1-5 (5 = most favourable) or null for Unknown. The overall score is NOT
produced by the model: the backend computes it from the ratings and the configured
rubric, and shows "Incomplete assessment" instead of a total when anything is Unknown.
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

Category = Literal[
    "new_product_or_service", "business_expansion", "process_improvement",
    "employee_experience", "technology_innovation", "compliance_and_risk", "other",
]
IdeaTypeKey = Literal["internal_improvement", "new_product", "new_revenue", "product_improvement",
                      "client_improvement"]
CriterionKey = str  # built-in keys: impact, alignment, feasibility, cost_effectiveness, effort, risk; companies may add their own
Confidence = Literal["low", "medium", "high"]


class CriterionRating(BaseModel):
    key: CriterionKey
    rating: Optional[int] = Field(
        default=None, description="1-5 where 5 is most favourable, or null when Unknown (missing evidence is not a 1)")
    rationale: str = Field(description="One or two sentences grounded only in the submission and listed sources")
    references: List[str] = Field(
        default_factory=list,
        description="Source ids the rationale relies on, e.g. IDEA-005.expected_impact, PROFILE-v1.priority-01 "
                    "or PROFILE-v1.company")
    confidence: Confidence = Field(description="Evidence sufficiency, not a probability")

    @field_validator("rating")
    @classmethod
    def _range(cls, v):
        if v is None:
            return None
        return max(1, min(5, int(v)))


class PriorityFit(BaseModel):
    priority_id: str = Field(description="One of the configured strategic priority ids, e.g. priority-01")
    rationale: str


class DepartmentSuggestion(BaseModel):
    department: str = Field(description="One of the allowed department names")
    reason: str = Field(description="Why this department is relevant")
    responsibility: str = Field(description="Proposed review responsibility, e.g. 'validate billing impact'")


class Risk(BaseModel):
    risk: str
    mitigation: str


class Improvements(BaseModel):
    """AI coach output (FR-04). Suggestions only: the original text is never overwritten."""
    suggested_title: str
    suggested_problem: str = Field(description="The problem being solved, in one or two sentences")
    suggested_solution: str = Field(description="The proposed solution, in one or two sentences")
    mvp_scope: str = Field(description="Smallest pilot that would test the idea")
    success_metrics: List[str] = Field(description="Measurable KPIs with a baseline to capture")
    edge_cases: List[str]
    clarifying_questions: List[str] = Field(description="Questions to ask the submitter; empty if none")


class BusinessCase(BaseModel):
    """For growth ideas (new products, revenue, our product or a client's product). Qualitative and
    grounded in the submission and company profile: no invented market sizes or revenue figures."""
    target_customer: str = Field(description="Who would use or pay, e.g. existing insurance clients")
    market_opportunity: str = Field(description="Why there is demand, from the submission and profile only")
    revenue_potential: str = Field(description="How it could earn or protect revenue; 'Unknown' if no evidence")
    client_impact: str = Field(description="Effect on clients and their end users")
    company_fit: str = Field(description="Fit with the company's products, domains, skills and constraints")
    key_assumptions: List[str] = Field(description="Commercial assumptions to test before investing")
    validation_steps: List[str] = Field(description="Cheap ways to test demand, e.g. three client interviews")


class AIReport(BaseModel):
    idea_type: Optional[IdeaTypeKey] = Field(
        default=None, description="The idea type: the contributor's choice if given, else your reading")
    category: Category
    summary: str = Field(description="Two-sentence neutral summary of the idea")
    strategic_priorities: List[PriorityFit] = Field(description="Every configured priority the idea supports")
    criteria: List[CriterionRating] = Field(description="Exactly one entry per criterion key")
    suggested_departments: List[DepartmentSuggestion] = Field(description="Departments that should take part")
    benefits: List[str]
    beneficiaries: List[str]
    assumptions: List[str] = Field(description="Unsupported estimates and claims, labelled as assumptions")
    missing_information: List[str] = Field(description="Specific facts needed; never invent them")
    risks: List[Risk]
    improvements: Improvements
    uncertainty: str = Field(description="What is most uncertain and why")
    confidence: Confidence
    recommended_next_step: str = Field(
        description="Advice to the human reviewer, e.g. 'Pilot with one squad'. Never approve or reject.")
    clarity: Literal["clear", "partly_clear", "vague"]
    business_case: Optional[BusinessCase] = Field(
        default=None, description="Required for growth idea types; null for internal improvements")
