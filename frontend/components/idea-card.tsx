import Link from "next/link"
import { Lock } from "lucide-react"

import { ScoreCell } from "@/components/idea-table"
import { StatusBadge } from "@/components/status-badge"
import { GROWTH_TYPES, IDEA_TYPE_LABELS, CATEGORY_LABELS, fmtDate } from "@/lib/format"
import type { IdeaSummary } from "@/lib/types"
import { cn } from "@/lib/utils"

const ACTION: Record<string, string> = { triage: "Triage", review: "Your review", decide: "Your decision", revise: "Revise" }

/** A scannable idea card for grid and board views: title first, then who, where and how it scores. */
export function IdeaCard({ i, showStatus = true, compact = false }: { i: IdeaSummary; showStatus?: boolean; compact?: boolean }) {
  const t = i.idea_type || i.suggested_idea_type
  const kind = t && GROWTH_TYPES.has(t) ? IDEA_TYPE_LABELS[t] : i.category ? CATEGORY_LABELS[i.category] ?? i.category : null
  return (
    <Link href={`/ideas/${i.id}`}
      className={cn("bg-card lift focus-visible:ring-ring group flex flex-col gap-3 rounded-2xl border p-4 shadow-xs focus-visible:ring-2 focus-visible:outline-none", i.my_action && "border-l-brand border-l-[3px]", !compact && "h-full")}>
      <div className="flex items-start justify-between gap-3">
        <span className="text-muted-foreground font-mono text-[11px]">{i.id}{i.visibility === "sensitive" && <Lock className="ml-1 inline size-3" aria-label="Sensitive" />}</span>
        <span className="bg-muted/70 flex items-center gap-1 rounded-lg px-2 py-0.5 text-sm"><span className="text-muted-foreground text-[10px] font-semibold">AI</span><ScoreCell i={i} /></span>
      </div>
      <h3 className={cn("font-semibold leading-snug group-hover:underline group-hover:underline-offset-2", compact ? "line-clamp-2 text-sm" : "line-clamp-2 text-[15px]")}>{i.title}</h3>
      {!compact && kind && <span className={cn("w-fit rounded-md px-2 py-0.5 text-[11px] font-medium", t && GROWTH_TYPES.has(t) ? "bg-secondary text-secondary-foreground" : "bg-muted text-navy")}>{kind}</span>}
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
        {showStatus && <StatusBadge status={i.status} />}
        {i.my_action && <span className="bg-brand text-navy rounded-full px-2 py-0.5 text-[11px] font-semibold">{ACTION[i.my_action]}</span>}
        <span className="text-muted-foreground ml-auto truncate text-xs">{i.submitter.split(" ")[0]} · {fmtDate(i.updated_at).split(",")[0]}</span>
      </div>
    </Link>
  )
}
