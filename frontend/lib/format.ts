import type { Confidence, IdeaStatus } from "./types"

export const CRITERION_LABELS: Record<string, string> = {
  impact: "Impact",
  alignment: "Strategic alignment",
  feasibility: "Feasibility",
  cost_effectiveness: "Cost effectiveness",
  effort: "Effort",
  risk: "Risk",
  business_value: "Business value",
  reusability: "Reusability",
  clarity: "Clarity",
}
export const CRITERION_WEIGHTS: Record<string, number> = {
  impact: 25, alignment: 20, feasibility: 20, cost_effectiveness: 15, effort: 10, risk: 10,
}

export const CATEGORY_LABELS: Record<string, string> = {
  new_product_or_service: "New product / service",
  business_expansion: "Business expansion",
  process_improvement: "Process improvement",
  employee_experience: "Employee experience",
  technology_innovation: "Technology innovation",
  compliance_and_risk: "Compliance & risk",
  other: "Other",
}

export const PRIORITY_LABELS: Record<string, string> = {
  "priority-01": "Productivity and efficiency",
  "priority-02": "Cost optimisation",
  "priority-03": "Quality and reliability",
  "priority-04": "Client value and retention",
  "priority-05": "Risk, security and compliance",
  "priority-06": "Employee experience",
  "priority-07": "Innovation and new revenue",
}

export const IDEA_TYPE_LABELS: Record<string, string> = {
  internal_improvement: "Internal improvement",
  new_product: "New product or service",
  new_revenue: "New revenue or market",
  product_improvement: "Improve our product",
  client_improvement: "Improve a client's product",
}

export const GROWTH_TYPES = new Set(["new_product", "new_revenue", "product_improvement", "client_improvement"])

export function ideaTypeStyle(t: string | null | undefined) {
  if (!t) return ""
  return GROWTH_TYPES.has(t) ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-slate-300 text-slate-700"
}

export const ROLE_LABELS: Record<string, string> = {
  EMP: "Employee", REV: "Reviewer", SME: "Specialist", DEP: "Department head", LDR: "Leadership", OWN: "Owner", ADM: "Admin", PLT: "Platform admin",
}

/** What each role can do, in one line (Personas, Roles & Permissions Matrix). */
export const ROLE_HELP: Record<string, string> = {
  EMP: "Submits ideas and browses company ideas",
  REV: "Triages new ideas and routes them for review",
  SME: "Gives expert review on risk, cost or security",
  DEP: "Decides ideas for their department",
  LDR: "Decides high-value and cross-department ideas",
  OWN: "Delivers approved ideas and reports results",
  ADM: "Manages people, roles and company settings",
  PLT: "Creates and manages customer companies",
}

export const RECOMMENDATION_LABELS: Record<string, string> = {
  support: "Support",
  support_with_conditions: "Support with conditions",
  needs_revision: "Needs revision",
  do_not_support: "Do not support",
}

export const STATUS_STYLES: Record<IdeaStatus, string> = {
  Submitted: "bg-slate-100 text-slate-700 border-slate-200",
  "Under Review": "bg-blue-50 text-blue-700 border-blue-200",
  "Needs Revision": "bg-[#FFF4DA] text-[#8A4B08] border-amber-200",
  "Decision Pending": "bg-[#FFF1E8] text-[#9A3A0C] border-orange-200",
  Approved: "bg-green-50 text-green-800 border-green-200",
  Rejected: "bg-red-50 text-red-700 border-red-200",
  Parked: "bg-slate-100 text-slate-600 border-slate-200",
  Withdrawn: "bg-slate-50 text-slate-500 border-slate-200",
  "In Implementation": "bg-[#E6F8F6] text-[#0B5F57] border-teal-200",
  Implemented: "bg-[#E6F8F6] text-[#0B5F57] border-teal-300",
  "Impact Verified": "bg-green-100 text-green-800 border-green-300",
  Closed: "bg-slate-200 text-slate-700 border-slate-300",
}

export const STATUS_DOT: Record<IdeaStatus, string> = {
  Submitted: "bg-slate-500", "Under Review": "bg-blue-600", "Needs Revision": "bg-amber-500",
  "Decision Pending": "bg-orange-500", Approved: "bg-green-600", Rejected: "bg-red-600", Parked: "bg-slate-400",
  Withdrawn: "bg-slate-300", "In Implementation": "bg-teal-500", Implemented: "bg-teal-600",
  "Impact Verified": "bg-green-700", Closed: "bg-slate-500",
}

/** One plain line per status: what it means and who acts next (UX spec section 9). */
export const STATUS_HELP: Record<IdeaStatus, string> = {
  Submitted: "Waiting for the reporting manager (or a reviewer) to pick it up",
  "Under Review": "Being reviewed by the manager or an approver",
  "Needs Revision": "The submitter needs to update it",
  "Decision Pending": "Above the budget limit: waiting for leadership's decision",
  Approved: "Approved. The submitter owns it: build the team and plan the milestones",
  Rejected: "Declined, with a reason",
  Parked: "Deferred for now",
  Withdrawn: "Withdrawn by the submitter",
  "In Implementation": "Being delivered",
  Implemented: "Delivered. Waiting for verified results",
  "Impact Verified": "Results independently verified",
  Closed: "Complete",
}

/** The main path, for the lifecycle stepper. */
export const MAIN_PATH: IdeaStatus[] = [
  "Submitted", "Under Review", "Decision Pending", "Approved", "In Implementation", "Implemented", "Impact Verified", "Closed",
]

export function scoreTone(score: number | null | undefined) {
  if (score == null) return "text-muted-foreground"
  if (score >= 70) return "text-emerald-600"
  if (score >= 55) return "text-amber-600"
  return "text-rose-600"
}

export function ratingTone(r: number | null) {
  if (r == null) return "bg-muted"
  if (r >= 4) return "bg-emerald-500"
  if (r === 3) return "bg-amber-500"
  return "bg-rose-500"
}

/** What "confidence" on a criterion means. It is about evidence, not about how good the idea is. */
export const CONFIDENCE_HELP: Record<Confidence, string> = {
  low: "Low evidence: the rating rests mainly on the employee's own description or on assumptions.",
  medium: "Medium evidence: partly supported by documents or company context; key facts are still missing.",
  high: "High evidence: directly supported by the company profile, verified company evidence or validation records.",
}

export const CONFIDENCE_STYLES: Record<Confidence, string> = {
  high: "border-emerald-200 text-emerald-700",
  medium: "border-amber-200 text-amber-800",
  low: "border-rose-200 text-rose-700",
}

export function fmtDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
}

export function inr(n: number | null | undefined) {
  return n == null ? "–" : "INR " + Math.round(n).toLocaleString("en-IN")
}

// Labels of company/platform AI model entries (ids like "m-1a2b3c4d"), filled from /api/meta.
const MODEL_LABELS: Record<string, string> = {}
export function registerProviderLabels(providers: { name: string; label: string }[] | undefined) {
  for (const p of providers ?? []) MODEL_LABELS[p.name] = p.label
}

export function providerLabel(provider: string | null, model: string | null) {
  if (!provider) return "Unknown engine"
  if (provider === "offline") return "Offline rubric (no AI)"
  if (provider === "auto") return "the default model"
  const names: Record<string, string> = { gemini: "Gemini", anthropic: "Claude", openai: "OpenAI-compatible", ...MODEL_LABELS }
  return `${names[provider] ?? provider}${model ? ` · ${model}` : ""}`
}
