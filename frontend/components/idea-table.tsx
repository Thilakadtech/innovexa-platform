"use client"

import Link from "next/link"
import { Loader2, Lock } from "lucide-react"

import { StatusBadge } from "@/components/status-badge"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { CATEGORY_LABELS, GROWTH_TYPES, IDEA_TYPE_LABELS, fmtDate, scoreTone } from "@/lib/format"
import type { IdeaSummary } from "@/lib/types"
import { cn } from "@/lib/utils"

const ACTION_LABEL: Record<string, string> = {
  triage: "Triage", review: "Your review", decide: "Your decision", revise: "Revise",
}

export function ScoreCell({ i }: { i: IdeaSummary }) {
  if (i.evaluation_status === "pending") return <Loader2 className="text-muted-foreground ml-auto size-4 animate-spin" />
  if (i.evaluation_status === "failed") return <span className="text-muted-foreground text-xs">AI unavailable</span>
  if (i.assessment_complete === false) return <span className="text-muted-foreground text-xs" title="Some criteria are Unknown">Incomplete</span>
  return <span className={cn("font-semibold tabular-nums", scoreTone(i.weighted_score))}>{i.weighted_score?.toFixed(1) ?? "–"}</span>
}

export function IdeaTable({ ideas, showSubmitter, showScore = true, showAction = false }: {
  ideas: IdeaSummary[]; showSubmitter?: boolean; showScore?: boolean; showAction?: boolean
}) {
  if (!ideas.length) return <p className="text-muted-foreground py-10 text-center text-sm">No ideas here yet.</p>
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-24">ID</TableHead>
          <TableHead>Idea</TableHead>
          {showSubmitter && <TableHead>Contributor</TableHead>}
          <TableHead>Status</TableHead>
          {showScore && <TableHead className="text-right">AI score</TableHead>}
          <TableHead className="text-right">Updated</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {ideas.map((i) => (
          <TableRow key={i.id} className="cursor-pointer">
            <TableCell className="text-muted-foreground font-mono text-xs">
              <Link href={`/ideas/${i.id}`}>{i.id}</Link>
            </TableCell>
            <TableCell className="max-w-md whitespace-normal">
              <Link href={`/ideas/${i.id}`} className="font-medium hover:underline">{i.title}</Link>
              {i.visibility === "sensitive" && <Lock className="text-muted-foreground ml-1 inline size-3" aria-label="Sensitive" />}
              <div className="text-muted-foreground mt-0.5 flex flex-wrap items-center gap-x-2 text-xs">
                <span>{i.department}</span>
                {(i.idea_type || i.suggested_idea_type) && GROWTH_TYPES.has((i.idea_type || i.suggested_idea_type)!) ? (
                  <span className="text-emerald-700">· {IDEA_TYPE_LABELS[(i.idea_type || i.suggested_idea_type)!]}</span>
                ) : i.category && <span>· {CATEGORY_LABELS[i.category] ?? i.category}</span>}
                {i.clarity === "vague" && <span className="text-amber-700">· needs clarification</span>}
                {i.revision > 1 && <span>· revision {i.revision}</span>}
                {i.route === "leadership" && <span>· leadership route</span>}
                {i.route === "hold" && i.status !== "Submitted" && <span className="text-amber-700">· policy on hold</span>}
                {showAction && i.my_action && <Badge className="h-4 px-1.5 text-[10px]">{ACTION_LABEL[i.my_action]}</Badge>}
              </div>
            </TableCell>
            {showSubmitter && <TableCell className="text-sm">{i.submitter}</TableCell>}
            <TableCell><StatusBadge status={i.status} /></TableCell>
            {showScore && <TableCell className="text-right"><ScoreCell i={i} /></TableCell>}
            <TableCell className="text-muted-foreground text-right text-xs">{fmtDate(i.updated_at)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
