"""The structured assessment every AI provider must return (PRD section 5).

Ratings are 1-5 (5 = most favourable) or null for Unknown. The overall score is NOT
produced by the model: the backend computes it from the ratings and the configured
rubric, and shows "Incomplete assessment" instead of a total when anything is Unknown.

prompt-v5 adds three sections (AssessmentV5 makes them required for live models):
- idea_understanding: what the selected idea actually proposes, in the employee's terms;
- strategic_alignment: an explicit class (strong .. insufficient company context) with per-priority links;
- problem_validation: whether the problem is shown to exist in THIS company, kept separate from alignment.
Strategic relevance never proves that a problem exists. The problem-validation STATUS is set by the backend
from records made by authorised people; the model only describes evidence, gaps and who should validate.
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
AlignmentClass = Literal["strong", "moderate", "weak", "none", "insufficient_context"]
ProblemStatus = Literal["not_assessed", "not_validated", "partially_validated", "validated", "disputed", "not_required"]
ClaimKind = Literal["employee_claim", "ai_inference", "supporting_evidence", "company_verified", "contradictory_evidence"]
ALIGNMENT_LABELS = {"strong": "Strong alignment", "moderate": "Moderate alignment", "weak": "Weak alignment",
                    "none": "No demonstrated alignment", "insufficient_context": "Insufficient company context"}
PROBLEM_LABELS = {"not_assessed": "Not assessed", "not_validated": "Not validated by company",
                  "partially_validated": "Partially validated", "validated": "Validated",
                  "disputed": "Validation disputed", "not_required": "Validation not required"}
PLAUSIBLE_NOT_ESTABLISHED = ("The problem is plausible based on the employee's description, but its prevalence and "
                             "business impact within this company have not yet been established.")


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
    missing_evidence: List[str] = Field(default_factory=list, description="What would be needed to rate this with more confidence")
    assumptions: List[str] = Field(default_factory=list, description="Assumptions this rating depends on")

    @field_validator("rating", mode="before")
    @classmethod
    def _range(cls, v):
        """Strict: a rating outside 1-5 (or a fraction) is invalid output, never silently clamped."""
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            raise ValueError("rating must be an integer 1-5 or null")
        try:
            f = float(v)
        except ValueError as e:
            raise ValueError("rating must be an integer 1-5 or null") from e
        if f != int(f) or not 1 <= f <= 5:
            raise ValueError(f"rating {v!r} is outside 1-5")
        return int(f)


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


class Alternative(BaseModel):
    """A different proposal the coach offers alongside (never instead of) the employee's own idea."""
    title: str
    description: str
    why: str = Field(description="Why this alternative may help")
    changes_scope: bool = False
    changes_users: bool = False
    changes_objectives: bool = False


class Improvements(BaseModel):
    """AI coach output (FR-04). Suggestions only: the original text is never overwritten. Suggested title, problem
    and solution REFINE the employee's own proposal (same scope, users and objective); anything that changes the
    proposal goes into `alternatives`. The employee accepts a suggestion explicitly, which creates a new revision."""
    suggested_title: str
    suggested_problem: str = Field(description="The problem being solved, in one or two sentences")
    suggested_solution: str = Field(description="The proposed solution, in one or two sentences")
    what_changed: str = Field(default="", description="What the suggested wording improves compared with the original")
    why: str = Field(default="", description="Why the change may help a reviewer")
    changes_scope: bool = Field(default=False, description="True only if the suggestion changes scope, users or objective")
    alternatives: List[Alternative] = Field(default_factory=list, description="Optional different proposals, clearly separate")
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


class IdeaUnderstanding(BaseModel):
    """What the selected idea proposes, from its own fields and documents only."""
    summary: str = Field(description="Neutral two-to-four sentence description of the proposal as the employee describes it")
    problem_statement: str = Field(description="The problem the idea addresses, as stated or clearly implied")
    intended_users: str = Field(description="Who would use or benefit, as described")
    proposed_solution: str = Field(description="What the employee proposes to do")
    key_elements: List[str] = Field(description="The concrete elements of the proposal (steps, rules, components)")
    expected_outcomes: List[str] = Field(default_factory=list, description="Outcomes the employee expects (claims, not facts)")


class Claim(BaseModel):
    statement: str
    kind: ClaimKind = Field(description="employee_claim | ai_inference | supporting_evidence | company_verified | contradictory_evidence")
    references: List[str] = Field(default_factory=list)


class ValidatorSuggestion(BaseModel):
    who: str = Field(description="Department or role, e.g. HR, Finance, Information Security, process owner")
    why: str


class ProblemValidationView(BaseModel):
    problem: str = Field(description="What problem the idea is trying to solve")
    who_experiences: str = Field(description="Who experiences it, per the submission")
    company_relevance: str = Field(description="Is the problem relevant to this company, and why")
    evidence: List[Claim] = Field(default_factory=list, description="Each statement labelled by kind, with references")
    frequency: str = Field(description="How often it occurs, or 'Not established'")
    current_impact: str = Field(description="Its current impact, or 'Not established'")
    missing_evidence: List[str] = Field(description="Evidence needed to establish the problem and its impact")
    suggested_validators: List[ValidatorSuggestion] = Field(description="Who should validate (advisory)")
    next_steps: List[str] = Field(description="Practical validation actions, e.g. a short survey or small pilot")
    conclusion: str = Field(description="One or two sentences; never claims the problem is verified")
    status: ProblemStatus = Field(default="not_assessed", description="Set by the backend from human validation records")
    status_source: str = Field(default="", description="Set by the backend")


class PriorityAlignment(BaseModel):
    priority_id: str
    connection: Literal["direct", "indirect", "weak"]
    rationale: str = Field(description="How the proposed OUTCOME (not keywords) supports the priority")
    references: List[str] = Field(default_factory=list)


class StrategicAlignment(BaseModel):
    classification: AlignmentClass
    explanation: str = Field(description="Why this class; separate from whether the problem is proven")
    priorities: List[PriorityAlignment] = Field(default_factory=list)
    basis: str = Field(default="", description="Set by the backend: what the company priorities are based on")


ValueType = Literal["time_saved", "cost_saved", "quality", "customer_value", "new_revenue", "risk_reduction",
                    "employee_experience", "reuse", "other"]
VALUE_TYPE_LABELS = {"time_saved": "Time saved", "cost_saved": "Cost saved", "quality": "Quality and fewer defects",
                     "customer_value": "Customer value", "new_revenue": "New revenue or scope",
                     "risk_reduction": "Lower risk", "employee_experience": "Employee experience",
                     "reuse": "Reusable across teams or customers", "other": "Other value"}


class ValueItem(BaseModel):
    type: ValueType
    description: str = Field(description="The value in plain words, e.g. 'about 12 squad-lead hours a week'")
    basis: Literal["employee_claim", "employee_measured", "ai_estimate"] = Field(
        description="employee_claim (stated), employee_measured (results the employee reports measuring) or "
                    "ai_estimate (your reading). Never verified: only the company verifies value.")
    who_benefits: str = ""
    references: List[str] = Field(default_factory=list)


class ValueAssessment(BaseModel):
    """THE core question: what value does this idea bring to the company? Potential vs realised is kept apart,
    and nothing here is verified (verification happens in delivery, by people)."""
    summary: str = Field(description="One or two sentences: the value this brings to the company")
    items: List[ValueItem] = Field(default_factory=list)
    scale: Literal["individual", "team", "department", "company", "customers", "unknown"] = "unknown"
    realisation: Literal["potential", "partly_realised", "realised_claimed"] = Field(
        default="potential", description="potential (not built), partly_realised (POC/pilot), realised_claimed (in use, as claimed)")
    evidence_needed: List[str] = Field(default_factory=list, description="What would show the value is real")
    confidence: Confidence = "low"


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
    idea_understanding: Optional[IdeaUnderstanding] = None
    strategic_alignment: Optional[StrategicAlignment] = None
    problem_validation: Optional[ProblemValidationView] = None
    value_assessment: Optional[ValueAssessment] = None


class AssessmentV5(AIReport):
    """What a live model must return under prompt-v5: the three new sections are required."""
    idea_understanding: IdeaUnderstanding
    strategic_alignment: StrategicAlignment
    problem_validation: ProblemValidationView
