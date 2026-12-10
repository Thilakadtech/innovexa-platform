// Delivery tracking API client (backend router mounted at /api/delivery).
import { apiFetch } from "@/lib/api";

export type Health = "not_started" | "on_track" | "at_risk" | "blocked" | "completed";
export type MilestoneStatus = "planned" | "in_progress" | "done";

export type Verification = "unverified" | "verified" | "returned" | "rejected" | "needs_evidence";
export type VerifyDecision = "verify" | "reject" | "request_evidence" | "return";
export type OutcomeCategory = "financial" | "operational" | "customer" | "employee" | "technical" | "learning";
export type BaselineStatus = "not_established" | "measuring" | "established" | "new_zero" | "unavailable";
export type TargetStatus = "proposed" | "provisional" | "approved";
export type AchievementStage = "validated_idea" | "working_poc" | "pilot_completed" | "implemented" | "impact_verified";
export type ResultStatus = "no_result" | "awaiting" | "needs_evidence" | "verified" | "returned" | "rejected";

export const OUTCOME_CATEGORIES: Record<OutcomeCategory, string> = {
  financial: "Financial", operational: "Operational", customer: "Customer", employee: "Employee",
  technical: "Technical", learning: "Learning and experimentation",
};
export const ACHIEVEMENT_STAGES: Record<AchievementStage, string> = {
  validated_idea: "Validated idea", working_poc: "Working POC", pilot_completed: "Pilot completed",
  implemented: "Implemented", impact_verified: "Business impact verified",
};
export const RESULT_STATUS: Record<ResultStatus, { label: string; tone: string }> = {
  no_result: { label: "No result reported", tone: "border-border text-muted-foreground" },
  awaiting: { label: "Awaiting verification", tone: "border-amber-200 bg-amber-50 text-amber-800" },
  needs_evidence: { label: "Evidence required", tone: "border-amber-200 bg-amber-50 text-amber-800" },
  verified: { label: "Verified result", tone: "border-green-200 bg-green-50 text-success" },
  returned: { label: "Returned for correction", tone: "border-rose-200 bg-rose-50 text-rose-700" },
  rejected: { label: "Rejected", tone: "border-rose-200 bg-rose-50 text-rose-700" },
};
export const BASELINE_LABEL: Record<BaselineStatus, string> = {
  not_established: "Baseline not established", measuring: "Baseline measurement in progress",
  established: "Baseline established", new_zero: "Baseline established (new metric, zero)",
  unavailable: "Baseline unavailable",
};
export const TARGET_LABEL: Record<TargetStatus, string> = {
  proposed: "Target proposed", provisional: "Target provisional", approved: "Target approved",
};

export interface Measurement {
  id: number; on: string; value: number; period: string; evidence_ref: string; note: string;
  reported_by: string; reported_by_id: string | null; verification: Verification; verification_label?: string;
  verified_by: string | null; verified_at: string | null; verification_note: string | null; can_verify?: boolean;
}
export interface Outcome {
  id: number; category: OutcomeCategory; category_label: string; title: string; description: string;
  evidence_ref: string; evidence_missing: boolean; achievement_stage: AchievementStage | null;
  achievement_stage_label: string | null; on: string; status: Verification; status_label: string;
  reported_by: string; reported_by_id: string | null; verified_by: string | null; verified_at: string | null;
  verification_note: string | null; can_verify?: boolean;
}
export interface ReviewEvent {
  id: number; subject: "measurement" | "outcome" | "metric"; subject_id: number; action: string;
  comment: string; evidence_ref: string; actor: string; at: string;
}
export interface PrimaryMetric {
  id: number; name: string; unit: string; direction: "increase" | "decrease" | "target";
  outcome_category: OutcomeCategory; outcome_category_label: string;
  baseline: number | null; baseline_status: BaselineStatus; baseline_status_label: string;
  planned: number; target_max: number | null; target_status: TargetStatus; target_status_label: string;
  actual: number | null; actual_period: string | null; actual_verification: Verification | null;
  verified_actual: number | null; verified_period: string | null; verified_attainment_pct: number | null;
  verified_target_met: boolean | null; verification_status: ResultStatus;
  attainment_note: string | null; attainment_basis: string;
}
export interface Metric {
  id: number; name: string; unit: string; kind: "financial" | "nonfinancial";
  direction: "increase" | "decrease" | "target"; baseline: number | null; baseline_period: string;
  baseline_unavailable_reason: string | null; planned: number; target_period: string;
  contributor_estimate: string; ai_projection: string; planned_source: string; evidence_ref: string;
  assumptions: string; recurring: boolean; measurement_owner: string; drives_roi: boolean;
  planned_improvement: number | null; actual: number | null; actual_verification: Verification | null;
  realisation_pct: number | null; verified_actual: number | null; verified_improvement: number | null;
  verified_attainment_pct: number | null; measurements: Measurement[];
  attainment_note?: string | null; target_status?: TargetStatus; target_approved_by?: string | null;
  baseline_status: BaselineStatus; baseline_status_label: string; baseline_task: string; baseline_task_due: string | null;
  baseline_note: string; target_max: number | null; target_date: string | null; outcome_category: OutcomeCategory;
  outcome_category_label: string; expected_outcome: string; measurement_method: string; evidence_required: string;
  verifier_id: string | null; verifier: string; is_primary: boolean; actual_period: string | null;
  attainment_basis: string; target_met: boolean | null; target_status_label: string; target_review_note: string | null;
  verified_period: string | null; verified_by: string | null; verified_target_met: boolean | null;
  verification_status: ResultStatus;
}
export interface Roi { label: string; annual_benefit: number; net_first_year: number; roi_pct: number | null; payback_months: number | null }
export interface Milestone { id: number; title: string; owner: string; due_date: string; status: MilestoneStatus; completed_on: string | null; overdue: boolean }
export interface StatusUpdate { id?: number; on: string; author: string; health: Health; note: string }
export interface Initiative {
  id: number; title: string; summary: string; source_idea_ids: string[]; owner: string; owner_id: string | null;
  contributors: string; resource_note: string; sponsor: string; assigned_by: string | null;
  stage: "planning" | "in_implementation" | "implemented"; completion_note: string | null;
  start_date: string | null; target_date: string | null; health: Health; suggested_health: Health;
  milestones_summary: { total: number; done: number; overdue: number; progress_pct: number; next: { title: string; due_date: string } | null };
  avg_verified_attainment_pct: number | null; awaiting_verification: number;
  business_objective: string; expected_outcome: string; achievement_stage: AchievementStage | null;
  achievement_stage_label: string | null; primary_metric: PrimaryMetric | null; evidence_requested: number;
  outcomes_summary: { total: number; verified: number; categories: OutcomeCategory[] };
  roi_scenario_planned: Roi | null; roi_scenario_verified: Roi | null; metrics: Metric[];
  last_update: StatusUpdate | null; can_edit?: boolean; can_reassign?: boolean; idea_statuses?: Record<string, string>;
}
export interface InitiativeDetail extends Initiative {
  assumptions: { cost_per_hour: number; initial_cost: number; annual_maintenance: number; working_weeks: number };
  milestones: Milestone[]; updates: StatusUpdate[]; outcomes: Outcome[]; review_history: ReviewEvent[];
  can_review_target?: boolean;
}
export interface ImpactSummary {
  basis: string; initiatives: number; no_stage_confirmed: number; initiatives_with_verified_results: number;
  awaiting_verification: number; evidence_requested: number;
  achievement_reached: { stage: AchievementStage; label: string; initiatives: number }[];
  categories: {
    category: OutcomeCategory; label: string; initiatives: number;
    verified: { metric: string; unit: string; period: string; basis: "improvement" | "result"; value: number; initiative_id: number | null }[];
    outcomes: { initiative_id: number; title: string; stage: string | null }[];
  }[];
}
export interface Suggestions {
  label: string; source: string;
  ai_value_reading: { idea_id: string; type: string; description: string; basis: string }[];
  metrics: { name: string; unit: string; direction: string; category: OutcomeCategory; baseline_method: string }[];
  non_metric_outcomes: { title: string; category: OutcomeCategory; stage: AchievementStage | null; evidence: string }[];
  evidence_to_collect: string[]; target_approaches: string[]; measurement_risks: string[]; questions: string[];
}
export interface ImpactRow { metric: string; unit: string; period: string; improvement: number }
export interface Dashboard {
  as_of: string;
  simulation_label: string | null;
  meta?: { tenant: string | null; generated_at: string; data: "simulated" | "live"; scope: string };
  kpi_basis?: Record<"pipeline" | "decision_turnaround" | "approval_rate" | "implementation_rate" | "owner_coverage" | "verified_impact", string>;
  pipeline: Record<string, number>;
  kpis: {
    ideas: number; pending_reviews: number; decision_turnaround_days_median: number | null; decisions_count: number;
    approval_rate_pct: number | null; parked: number; implementation_rate_pct: number | null;
    owner_coverage_pct: number | null; approved_without_owner: string[];
  };
  verified_impact: ImpactRow[];
  unverified_impact: ImpactRow[];
  totals: {
    initiatives: number; ideas_in_delivery: number; health: Record<Health, number>;
    milestones_done: number; milestones_total: number; milestones_overdue: number;
    awaiting_verification: number; roi_scenario_planned_annual: number;
  };
  impact_summary?: ImpactSummary;
  initiatives: Initiative[];
}
export interface ApprovedIdea { id: string; title: string | null; department: string | null; tracked: boolean; can_assign: boolean }

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res: unknown = await apiFetch(`/api/delivery${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (res instanceof Response) {
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail ?? res.statusText);
    }
    return res.json() as Promise<T>;
  }
  return res as T; // apiFetch already parsed JSON
}
const body = (method: string, data: unknown): RequestInit => ({ method, body: JSON.stringify(data) });

type MetricInput = Omit<Metric, "id" | "actual" | "actual_verification" | "realisation_pct" | "verified_actual" |
  "verified_improvement" | "verified_attainment_pct" | "measurements" | "planned_improvement" | "baseline_status_label" |
  "outcome_category_label" | "verifier" | "actual_period" | "attainment_basis" | "target_met" | "target_status_label" |
  "verified_period" | "verified_by" | "verified_target_met" | "verification_status" | "target_review_note">;

export const deliveryApi = {
  dashboard: () => call<Dashboard>("/dashboard"),
  approvedIdeas: () => call<ApprovedIdea[]>("/approved-ideas"),
  initiatives: () => call<Initiative[]>("/initiatives"),
  initiative: (id: number) => call<InitiativeDetail>(`/initiatives/${id}`),
  createInitiative: (d: { title: string; source_idea_ids: string; owner_id: string; contributors?: string; resource_note?: string; sponsor?: string; target_date?: string }) =>
    call<InitiativeDetail>("/initiatives", body("POST", d)),
  updateInitiative: (id: number, d: Record<string, unknown>) => call<InitiativeDetail>(`/initiatives/${id}`, body("PATCH", d)),
  start: (id: number) => call<InitiativeDetail>(`/initiatives/${id}/start`, body("POST", {})),
  complete: (id: number, note: string) => call<InitiativeDetail>(`/initiatives/${id}/complete`, body("POST", { note })),
  addMilestone: (id: number, d: { title: string; owner: string; due_date: string }) =>
    call(`/initiatives/${id}/milestones`, body("POST", d)),
  updateMilestone: (id: number, d: { status: MilestoneStatus }) => call(`/milestones/${id}`, body("PATCH", d)),
  addUpdate: (id: number, d: { health: Health; note: string }) => call(`/initiatives/${id}/updates`, body("POST", d)),
  addMetric: (id: number, d: Partial<MetricInput> & Pick<MetricInput, "name" | "unit" | "planned">) =>
    call(`/initiatives/${id}/metrics`, body("POST", d)),
  addMeasurement: (metricId: number, d: { on: string; value: number; period: string; evidence_ref: string; note?: string }) =>
    call(`/metrics/${metricId}/measurements`, body("POST", d)),
  verify: (measurementId: number, decision: VerifyDecision, note: string) =>
    call<InitiativeDetail>(`/measurements/${measurementId}/verify`, body("POST", { decision, note })),
  addMeasurementEvidence: (measurementId: number, evidence_ref: string, note = "") =>
    call<InitiativeDetail>(`/measurements/${measurementId}/evidence`, body("POST", { evidence_ref, note })),
  approveTarget: (metricId: number, decision: "approve" | "provisional" = "approve", note = "") =>
    call<InitiativeDetail>(`/metrics/${metricId}/approve-target`, body("POST", { decision, note })),
  updateMetric: (metricId: number, d: Record<string, unknown>) => call<InitiativeDetail>(`/metrics/${metricId}`, body("PATCH", d)),
  setBaseline: (metricId: number, d: { status: BaselineStatus; value?: number | null; period?: string; evidence_ref?: string; reason?: string; task?: string; task_due?: string | null }) =>
    call<InitiativeDetail>(`/metrics/${metricId}/baseline`, body("POST", d)),
  addOutcome: (id: number, d: { category: OutcomeCategory; title: string; description?: string; evidence_ref?: string; achievement_stage?: AchievementStage | null; on?: string }) =>
    call<InitiativeDetail>(`/initiatives/${id}/outcomes`, body("POST", d)),
  addOutcomeEvidence: (outcomeId: number, evidence_ref: string, note = "") =>
    call<InitiativeDetail>(`/outcomes/${outcomeId}/evidence`, body("POST", { evidence_ref, note })),
  verifyOutcome: (outcomeId: number, decision: VerifyDecision, note: string) =>
    call<InitiativeDetail>(`/outcomes/${outcomeId}/verify`, body("POST", { decision, note })),
  suggestions: (id: number) => call<Suggestions>(`/initiatives/${id}/measurement-suggestions`),
  dataQuality: () => call<DataQuality>("/data-quality"),
};

export interface DataQuality {
  as_of: string;
  issues: { kind: string; ref: string; detail: string }[];
  counts: Record<string, number>;
  thresholds: { overdue_verification_days: number; status: string };
}

// ---------- formatting ----------
/** Readable numbers (Indian grouping), or null so callers can show a fallback. */
export const fmtNum = (v: number | null | undefined) => (v == null ? null : v.toLocaleString("en-IN", { maximumFractionDigits: 2 }));
export const inr = (n: number | null | undefined) => (n == null ? "–" : "INR " + Math.round(n).toLocaleString("en-IN"));
export const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v)}%`);
export const fmtDate = (s: string | null | undefined) =>
  s ? new Date(s + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "–";
// The person's local date (toISOString would give the UTC date, a day off in IST before 05:30).
export const todayIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
