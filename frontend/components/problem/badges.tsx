import { Badge } from "@/components/ui/badge"
import { LEVEL_TONE, VALIDATION_TONE, VALUE_TONE, type Level, type ProblemValidationStatus } from "@/lib/problems"
import { cn } from "@/lib/utils"

const LABEL: Record<ProblemValidationStatus, string> = {
  not_validated: "Not validated yet", partially_validated: "Partly validated", validated: "Validated",
  disputed: "Disputed", not_required: "Validation not required",
}

export function ValidationBadge({ status, className }: { status: ProblemValidationStatus; className?: string }) {
  return <Badge variant="outline" className={cn(VALIDATION_TONE[status], className)}>{LABEL[status]}</Badge>
}

export function SeverityBadge({ level }: { level: Level | null | undefined }) {
  if (!level || level === "unknown") return null
  return <Badge variant="outline" className={LEVEL_TONE[level]}>{level[0].toUpperCase() + level.slice(1)} severity</Badge>
}

export function ValueBadge({ level }: { level: Level | null | undefined }) {
  if (!level || level === "unknown") return null
  return <Badge variant="outline" className={VALUE_TONE[level]}>{level[0].toUpperCase() + level.slice(1)} value to solve</Badge>
}
