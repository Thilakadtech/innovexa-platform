import type { Confidence, IdeaStatus } from "./types"

export const CRITERION_LABELS: Record<string, string> = {
  impact: "Impact",
  alignment: "Strategic alignment",
  feasibility: "Feasibility",
  cost_effectiveness: "Cost effectiveness",
  effort: "Effort",
  risk: "Risk",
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
  EMP: "Employee", REV: "Reviewer", SME: "Specialist", DEP: "Dept head", LDR: "Leadership", OWN: "Owner", ADM: "Admin", PLT: "Platform admin",
}

export const RECOMMENDATION_LABELS: Record<string, string> = {
  support: "Support",
  support_with_conditions: "Support with conditions",
  needs_revision: "Needs revision",
  do_not_support: "Do not support",
}

export const STATUS_STYLES: Record<IdeaStatus, string> = {
  Submitted: "bg-slate-100 text-slate-700 border-slate-200",
  "Under Review": "bg-indigo-50 text-indigo-700 border-indigo-200",
  "Needs Revision": "bg-amber-50 text-amber-800 border-amber-200",
  "Decision Pending": "bg-violet-50 text-violet-700 border-violet-200",
  Approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
  Rejected: "bg-rose-50 text-rose-700 border-rose-200",
  Parked: "bg-zinc-100 text-zinc-600 border-zinc-200",
  Withdrawn: "bg-zinc-50 text-zinc-500 border-zinc-200",
  "In Implementation": "bg-sky-50 text-sky-700 border-sky-200",
  Implemented: "bg-teal-50 text-teal-700 border-teal-200",
  "Impact Verified": "bg-green-100 text-green-800 border-green-300",
  Closed: "bg-slate-200 text-slate-700 border-slate-300",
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

export function providerLabel(provider: string | null, model: string | null) {
  if (!provider) return "Unknown engine"
  if (provider === "offline") return "Offline rubric (no AI)"
  const names: Record<string, string> = { gemini: "Gemini", anthropic: "Claude", openai: "OpenAI-compatible" }
  return `${names[provider] ?? provider}${model ? ` · ${model}` : ""}`
}
