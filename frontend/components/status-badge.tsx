import { Badge } from "@/components/ui/badge"
import { STATUS_STYLES } from "@/lib/format"
import type { IdeaStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

export function StatusBadge({ status, className }: { status: IdeaStatus; className?: string }) {
  return (
    <Badge variant="outline" className={cn(STATUS_STYLES[status], className)}>
      {status}
    </Badge>
  )
}
