import type { Attachment } from "./api"
import type { IdeaStatus, ValidationRecord } from "./types"

export type ProblemValidationStatus = "not_validated" | "partially_validated" | "validated" | "disputed" | "not_required"
export type Level = "high" | "medium" | "low" | "unknown"

export interface ProblemSummary {
  id: string
  title: string
  department: string
  status: "open" | "solved" | "closed"
  statement: string
  submitter: string
  submitter_id: string | null
  created_at: string
  updated_at: string
  validation_status: ProblemValidationStatus
  validation_label: string
  validated_by: string | null
  supporters: number
  i_support: boolean
  idea_count: number
  severity: Level | null
  value_level: Level | null
}

export interface ProblemCheck {
  summary: string
  clarity: "clear" | "partly_clear" | "unclear"
  severity: Level
  evidence_strength: "claim_only" | "some_support" | "strong"
  value_level: Level
  value_to_company: string
  related_priorities: string[]
  missing: string[]
  questions: string[]
  suggested_validator: string
  by: string
  at: string
  note: string | null
}

export interface ProblemFull extends ProblemSummary {
  affected: string
  frequency: string
  impact: string
  evidence: string
  ai_check?: ProblemCheck | null
}

export interface LinkedIdea {
  id: string; title: string; status: IdeaStatus; submitter: string; department: string; created_at: string
  weighted_score: number | null; value_summary: string | null
}

export interface ProblemDetail {
  problem: ProblemFull
  ideas: LinkedIdea[]
  hidden_ideas: number
  validations: ValidationRecord[]
  attachments: Attachment[]
  history: { id: number; kind: string; actor: string; note: string | null; created_at: string; from_status?: string | null; to_status?: string | null }[]
  can_validate: boolean
  can_support: boolean
  can_propose: boolean
  is_filer: boolean
  visibility: "company" | "department"
  created_idea?: string
}

export interface ProblemList { problems: ProblemSummary[]; visibility: "company" | "department"; problem_first: boolean }

export interface IdeaProblems {
  items: (ProblemSummary & { evidence: string; affected: string; frequency: string; impact: string })[]
  hidden: number
  can_link: boolean
}

export const VALIDATION_TONE: Record<ProblemValidationStatus, string> = {
  not_validated: "border-amber-300 bg-amber-50 text-amber-800",
  partially_validated: "border-sky-300 bg-sky-50 text-sky-800",
  validated: "border-emerald-300 bg-emerald-50 text-emerald-800",
  disputed: "border-rose-300 bg-rose-50 text-rose-800",
  not_required: "border-slate-300 bg-slate-50 text-slate-700",
}

export const LEVEL_TONE: Record<Level, string> = {
  high: "border-rose-300 bg-rose-50 text-rose-800",
  medium: "border-amber-300 bg-amber-50 text-amber-800",
  low: "border-slate-300 bg-slate-50 text-slate-700",
  unknown: "border-slate-200 bg-white text-slate-500",
}

export const VALUE_TONE: Record<Level, string> = {
  high: "border-emerald-300 bg-emerald-50 text-emerald-800",
  medium: "border-teal-300 bg-teal-50 text-teal-800",
  low: "border-slate-300 bg-slate-50 text-slate-700",
  unknown: "border-slate-200 bg-white text-slate-500",
}

export const EVIDENCE_LABEL: Record<ProblemCheck["evidence_strength"], string> = {
  claim_only: "Filer's claim only",
  some_support: "Some support",
  strong: "Validated by the company",
}

export const CLARITY_LABEL: Record<ProblemCheck["clarity"], string> = {
  clear: "Clear", partly_clear: "Partly clear", unclear: "Unclear",
}
