export type RoleCode = "EMP" | "REV" | "SME" | "DEP" | "LDR" | "OWN" | "ADM" | "PLT"
export type IdeaStatus =
  | "Submitted" | "Under Review" | "Needs Revision" | "Decision Pending" | "Approved" | "Rejected" | "Parked"
  | "Withdrawn" | "In Implementation" | "Implemented" | "Impact Verified" | "Closed"

export interface User {
  id: string
  name: string
  department: string
  title: string
  roles: RoleCode[]
  sme_area: string | null
  tenant_id?: string
  tenant_name?: string | null
  manager_id?: string | null
}

export interface IdeaDetails {
  problem?: string | null
  solution?: string | null
  affected_people?: string | null
  evidence?: string | null
  target_customer?: string | null
  market_opportunity?: string | null
  revenue_model?: string | null
}

export type IdeaType = "internal_improvement" | "new_product" | "new_revenue" | "product_improvement" | "client_improvement"

export interface IdeaTypeInfo {
  key: IdeaType
  label: string
  hint: string
  growth: boolean
}

export interface Idea {
  id: string
  /** the submitter's reporting manager when it was submitted: reviews and approves it */
  manager_id?: string | null
  title: string
  department: string
  description: string
  expected_impact: string
  details: IdeaDetails | null
  visibility: "normal" | "sensitive" | null
  idea_type: IdeaType | null
  status: IdeaStatus
  revision: number
  submitter: string
  submitter_id: string | null
  reviewer: string | null
  participating_departments: string[] | null
  company_wide: boolean | null
  investment_inr: number | null
  risk_level: "low" | "medium" | "high" | null
  sensitive_data: boolean | null
  routing_confirmed_by: string | null
  created_at: string
  updated_at: string
}

export interface IdeaSummary {
  id: string
  title: string
  department: string
  status: IdeaStatus
  revision: number
  submitter: string
  submitter_id: string | null
  reviewer: string | null
  visibility: string | null
  idea_type: IdeaType | null
  suggested_idea_type: IdeaType | null
  participating_departments: string[] | null
  created_at: string
  updated_at: string
  weighted_score: number | null
  assessment_complete: boolean | null
  evaluation_status: "pending" | "done" | "failed" | null
  category: string | null
  clarity: "clear" | "partly_clear" | "vague" | null
  route: "hold" | "leadership" | "department_head" | "manager" | null
  my_action: "triage" | "review" | "decide" | "revise" | null
}

/** Built-in keys are impact, alignment, feasibility, cost_effectiveness, effort, risk; companies can add their own. */
export type CriterionKey = string
export type Confidence = "low" | "medium" | "high"

export interface CriterionRating {
  key: CriterionKey
  rating: number | null
  rationale: string
  references: string[]
  confidence: Confidence
}

export interface BusinessCase {
  target_customer: string
  market_opportunity: string
  revenue_potential: string
  client_impact: string
  company_fit: string
  key_assumptions: string[]
  validation_steps: string[]
}

export interface AIReport {
  idea_type: IdeaType | null
  business_case: BusinessCase | null
  category: string
  summary: string
  strategic_priorities: { priority_id: string; rationale: string }[]
  criteria: CriterionRating[]
  suggested_departments: { department: string; reason: string; responsibility: string }[]
  benefits: string[]
  beneficiaries: string[]
  assumptions: string[]
  missing_information: string[]
  risks: { risk: string; mitigation: string }[]
  improvements: {
    suggested_title: string
    suggested_problem: string
    suggested_solution: string
    mvp_scope: string
    success_metrics: string[]
    edge_cases: string[]
    clarifying_questions: string[]
  }
  uncertainty: string
  confidence: Confidence
  recommended_next_step: string
  clarity: "clear" | "partly_clear" | "vague"
}

export interface Evaluation {
  id: number
  idea_id: string
  revision: number
  status: "pending" | "done" | "failed"
  provider: string | null
  model: string | null
  requested_provider: string | null
  rubric_version: string | null
  prompt_version: string | null
  profile_version: number | null
  weighted_score: number | null
  complete: boolean | null
  report: AIReport | null
  error: string | null
  created_at: string
  completed_at: string | null
}

export interface Revision {
  id: number
  revision: number
  title: string
  department: string
  description: string
  expected_impact: string
  details: IdeaDetails | null
  change_note: string | null
  author: string | null
  created_at: string
}

export interface Comment {
  id: number
  revision: number
  author: string
  role: string
  body: string
  created_at: string
}

export interface HistoryEvent {
  id: number
  idea_id: string | null
  revision: number
  kind: string
  actor: string
  from_status: string | null
  to_status: string | null
  note: string | null
  created_at: string
}

export interface Review {
  id: number
  kind: "department" | "sme"
  department: string
  sme_area: string | null
  required: boolean
  status: "pending" | "submitted" | "stale"
  recommendation: "support" | "support_with_conditions" | "needs_revision" | "do_not_support" | null
  comments: string | null
  blocking: boolean
  reviewer_name: string | null
  reviewed_revision: number | null
  submitted_at: string | null
  can_submit: boolean
  stale: boolean
}

export interface Route {
  route: "hold" | "leadership" | "department_head" | "manager"
  label: string
  policy_version: number
  threshold_inr: number
  missing: string[]
  reasons: string[]
  sme_required: boolean
  sme_recommended?: boolean
  approver_name?: string
  manager_name?: string
  required_departments: string[]
  approver_department: string | null
  next_action: string
  active_policy_version?: number
  route_outdated?: boolean
}

export interface Decision {
  id: number
  outcome: string
  reason: string
  actor_name: string
  policy_version: number
  route: string
  ai_score: number | null
  created_at: string
}

export interface Action {
  to: IdeaStatus
  label: string
  enabled: boolean
  why: string
  reason_required: boolean
}

export interface IdeaDetail {
  idea: Idea
  evaluation: Evaluation | null
  evaluations: Evaluation[]
  revisions: Revision[]
  comments: Comment[]
  history: HistoryEvent[]
  decisions: Decision[]
  reviews: Review[]
  route: Route | null
  readiness: { ready: boolean; blockers: string[] } | null
  actions: Action[]
  allowed_transitions: IdeaStatus[]
  can_revise: boolean
  can_route: boolean
  is_submitter: boolean
  /** true when the viewer is the submitter's reporting manager */
  is_manager?: boolean
  manager?: { id: string; name: string; title: string; department: string } | null
  /** the project opened on approval (the submitter owns it by default) */
  initiative?: { id: number; title: string; owner: string; owner_id: string | null; stage: string; health: string; contributors: string } | null
  attachments?: import("./api").Attachment[]
  /** What each assessment reference points to: the company-profile priority or the idea text it quotes. */
  evidence?: Record<string, Evidence>
}

export interface Evidence { kind: "priority" | "company" | "idea"; label: string; quote: string }

export interface ProviderInfo {
  name: string
  label: string
  configured: boolean
  key_env: string | null
  default_model: string
  suggested_models: string[]
  key_source?: "company" | "server" | "platform" | null
  key_hint?: string | null
  base_url?: string | null
  custom?: boolean
  kind?: "openai" | "gemini" | "anthropic"
  model?: string | null
  scope?: "company" | "platform" | null
}

export interface Meta {
  departments: string[]
  statuses: IdeaStatus[]
  criteria: { key: CriterionKey; label: string; weight: number; anchors: string[] }[]
  rubric_version: string
  prompt_version: string
  strategic_priorities: { id: string; label: string; detail?: string | null }[]
  profile_source: string
  company: { name: string; industry: string; version: number }
  idea_types: IdeaTypeInfo[]
  roles: Record<RoleCode, string>
  reason_required: IdeaStatus[]
  policy: { version: number; threshold_inr: number }
  ai: {
    default_provider: string
    default_model: string | null
    resolved_provider: string
    providers: ProviderInfo[]
  }
}

export interface CompanyProfile {
  version: number
  name: string
  industry: string
  about: string
  domains: string[]
  products_services: { name: string; description: string }[]
  clients_markets: string | null
  strategic_priorities: { id: string; label: string; detail?: string | null }[]
  constraints: string | null
  note?: string | null
  created_by?: string
  created_at?: string | null
}

export interface CompanyProfileView {
  active: CompanyProfile
  versions: { version: number; note: string | null; created_by: string; created_at: string }[]
}
