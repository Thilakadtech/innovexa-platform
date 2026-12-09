/** Innovation-to-Impact (P0): maturity stages, pathways, programmes, panel decisions, rewards. */

export interface Stage { stage: number; key: string; label: string; bring: string | null; hint: string }

export const STAGES: Stage[] = [
  { stage: 1, key: "problem", label: "Problem / opportunity", bring: "A problem or opportunity", hint: "You have spotted a problem, a repetitive task, a customer pain point or an opportunity." },
  { stage: 2, key: "idea", label: "Proposed idea", bring: "A proposed solution", hint: "You have an idea for how to solve it." },
  { stage: 3, key: "concept", label: "Concept / design", bring: "A concept or design", hint: "You have a workflow, architecture, mock-up or technical design." },
  { stage: 4, key: "poc", label: "Working POC / prototype", bring: "A working POC or prototype", hint: "Something works and can be demonstrated." },
  { stage: 5, key: "pilot", label: "Pilot / tested solution", bring: "A tested pilot", hint: "It has been tried with an approved team, users or customer environment." },
  { stage: 6, key: "implemented", label: "Implemented / in use", bring: "An implemented innovation", hint: "It is in operational use today." },
  { stage: 7, key: "impact_verified", label: "Impact verified", bring: null, hint: "Outcomes independently verified with evidence." },
]
export const stageLabel = (n?: number | null) => STAGES.find((s) => s.stage === n)?.label ?? "Not stated"
export const isFastTrack = (n?: number | null) => (n ?? 0) >= 4

export interface Category { key: string; label: string; description?: string }
export interface Criterion { key: string; label: string; weight: number; description?: string; anchors?: string[] }
export interface RewardRule {
  key: string; stage: string; label: string; amount_inr: number | null; disclosed: boolean; requires: string; limit_group: string | null
}
export interface ProgrammeRules {
  first_in_wins: boolean; new_ideas_only: boolean; require_backlog_check: boolean; require_duplicate_check: boolean
  team_split_equal: boolean; redistribute_excluded_shares: boolean; panel_members_ineligible: boolean
  panel_decisions_final: boolean; confidentiality_ack_required: boolean; customer_approval_required: boolean
  customer_names: string[]; monthly_limits: { group: string; limit: number; basis: string }[]
}
export interface ProgrammeConfig {
  name: string; description: string; source?: string; active_from: string | null; active_to: string | null
  submissions_open: boolean; eligible_departments: string[]; categories: Category[]; multiple_categories?: boolean
  pathways: string[]; rubric: Criterion[]; validity_threshold: number; validity_definition?: string
  rules: ProgrammeRules; rewards: RewardRule[]; rewards_stack: boolean; rewards_note?: string
  panel_member_ids: string[]; poc_expectations?: string; pilot_expectations?: string
  sla: { working_days: number; confirmed: boolean; note: string; holidays: string[]; escalation_user_ids: string[] }
  showcase?: { cadence?: string; name?: string; note?: string }; contact?: string
}
export interface Programme {
  key: string; version: number; name: string; status: "draft" | "active" | "closed"; open: boolean
  config: ProgrammeConfig; note: string | null; created_by: string; created_at: string; rubric_version: string
}
export interface ProgrammeList {
  enabled?: boolean
  programmes: Programme[]; stages: Stage[]; pathways: Record<string, string>; outcomes: Record<string, string>
  templates: { key: string; name: string; source: string }[]
}

export interface Contributor { id: number; user_id: string; name: string; role: "lead" | "contributor"; contribution: string | null }
export interface Sla {
  working_days: number; confirmed: boolean; note: string; submitted_on: string; due_on: string
  decided_on: string | null; met: boolean | null; overdue: boolean; days_left: number | null
}
export interface AiEligibility { state: "no_assessment" | "other_rubric" | "incomplete" | "meets" | "below"; label: string; score?: number; threshold: number }
export interface PanelDecision {
  id: number; outcome: string; reason: string; actor_name: string; revision: number; programme_version: number
  ratings: Record<string, number> | null; panel_score: number | null; threshold: number | null; ai_score: number | null
  evidence: string | null; conflict_note: string | null; created_at: string
}
export interface Allocation { id: number; user_id: string; name: string; share: number; amount_inr: number | null; status: "allocated" | "excluded"; excluded_reason: string | null; period: string | null }
export interface Reward {
  id: number; milestone: string; reward_label: string; amount_inr: number | null; status: "approved" | "declined" | "fulfilled"
  reason: string; decided_by_name: string; decided_at: string; programme_version: number; fulfilment_ref: string | null
  rule: RewardRule; allocations: Allocation[]
}
export interface EligibilityRecord { status?: string; note?: string; by?: string; at?: string; reference?: string; earliest_id?: string; later_ids?: string[]; required?: boolean; customers?: string[] }
export interface InnovationView {
  maturity_stage: number | null; stage_label: string | null; pathway: "new_idea" | "fast_track" | null; pathway_label: string | null
  categories: string[]; contributors: Contributor[]; can_edit_team: boolean
  programme: null | {
    key: string; version: number; name: string; rubric: Criterion[]; rubric_version: string; threshold: number
    validity_definition?: string; categories: Category[]; rewards: RewardRule[]; rewards_note?: string; rules: ProgrammeRules
    panel: { id: string; name: string }[]; status: string | null; status_label: string | null
    eligibility: { backlog?: EligibilityRecord; duplicate?: EligibilityRecord; customer?: EligibilityRecord }
    ai: AiEligibility; sla: Sla | null; decisions: PanelDecision[]; valid: boolean; rewards_awarded: Reward[]
    is_panel: boolean; conflicted: boolean; can_decide: boolean
  }
}

export const OUTCOME_LABELS: Record<string, string> = {
  valid: "Valid", needs_clarification: "Needs clarification", needs_revision: "Needs revision", not_eligible: "Not eligible",
  duplicate: "Duplicate (earlier submission wins)", already_in_backlog: "Already planned / in backlog",
  approved_for_poc: "Approved for POC", approved_for_pilot: "Approved for pilot", approved_for_rollout: "Approved for rollout",
  poc_validated: "POC / prototype validated", implementation_confirmed: "Implementation confirmed",
  business_impact_confirmed: "New scope or billing confirmed", parked: "Parked", rejected: "Rejected",
}

export const inrOrUndisclosed = (n: number | null | undefined) =>
  n == null ? "Amount not yet disclosed" : `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`

/** A calendar date (YYYY-MM-DD) without a time of day, e.g. "18 Dec 2026". */
export const fmtDay = (s?: string | null) =>
  s ? new Date(`${s.slice(0, 10)}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : ""

/** Value to the company: expected (claim + AI reading), measured and verified, never added together. */
export interface ValueView {
  summary: string | null
  items: { type: string; label: string; description: string; basis: "employee_claim" | "employee_measured" | "ai_estimate"; who_benefits?: string }[]
  scale: string | null; realisation: string | null; realisation_label: string | null
  evidence_needed: string[]; confidence: string | null; assessed: boolean
  stage: number | null; stage_label: string | null
  claimed: { label: string; text: string }[]
  measured: { metric: string; unit: string; baseline: number | null; target: number | null; value: number; period: string; on: string; reported_by?: string }[]
  verified: { metric: string; unit: string; baseline: number | null; target: number | null; value: number; period: string; on: string; verified_by?: string }[]
}
export const BASIS_LABELS: Record<string, string> = {
  employee_claim: "Employee claim", employee_measured: "Measured by the employee", ai_estimate: "AI reading",
}
