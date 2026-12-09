// Delivery tracking API client (backend router mounted at /api/delivery).
import { apiFetch } from "@/lib/api";

export type Health = "not_started" | "on_track" | "at_risk" | "blocked" | "completed";
export type MilestoneStatus = "planned" | "in_progress" | "done";

export type Verification = "unverified" | "verified" | "returned";
export interface Measurement {
  id: number; on: string; value: number; period: string; evidence_ref: string; note: string;
  reported_by: string; reported_by_id: string | null; verification: Verification;
  verified_by: string | null; verified_at: string | null; verification_note: string | null; can_verify?: boolean;
}
export interface Metric {
  id: number; name: string; unit: string; kind: "financial" | "nonfinancial";
  direction: "increase" | "decrease"; baseline: number | null; baseline_period: string;
  baseline_unavailable_reason: string | null; planned: number; target_period: string;
  contributor_estimate: string; ai_projection: string; planned_source: string; evidence_ref: string;
  assumptions: string; recurring: boolean; measurement_owner: string; drives_roi: boolean;
  planned_improvement: number | null; actual: number | null; actual_verification: Verification | null;
  realisation_pct: number | null; verified_actual: number | null; verified_improvement: number | null;
  verified_attainment_pct: number | null; measurements: Measurement[];
  attainment_note?: string | null; target_status?: "approved" | "provisional"; target_approved_by?: string | null;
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
  roi_scenario_planned: Roi | null; roi_scenario_verified: Roi | null; metrics: Metric[];
  last_update: StatusUpdate | null; can_edit?: boolean; can_reassign?: boolean; idea_statuses?: Record<string, string>;
}
export interface InitiativeDetail extends Initiative {
  assumptions: { cost_per_hour: number; initial_cost: number; annual_maintenance: number; working_weeks: number };
  milestones: Milestone[]; updates: StatusUpdate[];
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
  "verified_improvement" | "verified_attainment_pct" | "measurements" | "planned_improvement">;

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
  verify: (measurementId: number, accept: boolean, note: string) =>
    call<InitiativeDetail>(`/measurements/${measurementId}/verify`, body("POST", { accept, note })),
  approveTarget: (metricId: number) => call<InitiativeDetail>(`/metrics/${metricId}/approve-target`, body("POST", {})),
  dataQuality: () => call<DataQuality>("/data-quality"),
};

export interface DataQuality {
  as_of: string;
  issues: { kind: string; ref: string; detail: string }[];
  counts: Record<string, number>;
  thresholds: { overdue_verification_days: number; status: string };
}

// ---------- formatting ----------
export const inr = (n: number | null | undefined) => (n == null ? "–" : "INR " + Math.round(n).toLocaleString("en-IN"));
export const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v)}%`);
export const fmtDate = (s: string | null | undefined) =>
  s ? new Date(s + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "–";
// The person's local date (toISOString would give the UTC date, a day off in IST before 05:30).
export const todayIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
