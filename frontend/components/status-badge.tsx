import { Badge } from "@/components/ui/badge"
import { STATUS_DOT, STATUS_STYLES } from "@/lib/format"
import type { IdeaStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Status chip: soft fill, a coloured dot and the plain status name (colour is never the only cue). */
export function StatusBadge({ status, className }: { status: IdeaStatus; className?: string }) {
  return (
    <Badge variant="outline" className={cn("gap-1.5 border-transparent pl-2", STATUS_STYLES[status], className)}>
      <span aria-hidden className={cn("size-1.5 rounded-full", STATUS_DOT[status])} />
      {status}
    </Badge>
  )
}
