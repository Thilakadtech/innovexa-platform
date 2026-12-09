"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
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

function Meta({ i, showAction }: { i: IdeaSummary; showAction?: boolean }) {
  const t = i.idea_type || i.suggested_idea_type
  return (
    <div className="text-muted-foreground mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
      <span>{i.department}</span>
      {t && GROWTH_TYPES.has(t) ? <span className="text-[#0B5F57]">· {IDEA_TYPE_LABELS[t]}</span>
        : i.category && <span>· {CATEGORY_LABELS[i.category] ?? i.category}</span>}
      {i.clarity === "vague" && <span className="text-warning">· needs detail</span>}
      {i.revision > 1 && <span>· v{i.revision}</span>}
      {i.route === "hold" && i.status !== "Submitted" && <span className="text-warning">· policy on hold</span>}
      {showAction && i.my_action && <Badge variant="outline" className="border-navy/30 text-navy h-5 px-2 text-[10px]">{ACTION_LABEL[i.my_action]}</Badge>}
    </div>
  )
}

export function IdeaTable({ ideas, showSubmitter, showScore = true, showAction = false, empty = "No ideas here yet." }: {
  ideas: IdeaSummary[]; showSubmitter?: boolean; showScore?: boolean; showAction?: boolean; empty?: string
}) {
  const router = useRouter()
  if (!ideas.length) return <p className="text-muted-foreground py-12 text-center text-sm">{empty}</p>
  return (
    <>
      <div className="hidden md:block">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-24 pl-5">ID</TableHead>
              <TableHead>Idea</TableHead>
              {showSubmitter && <TableHead>Contributor</TableHead>}
              <TableHead>Status</TableHead>
              {showScore && <TableHead className="text-right">AI score</TableHead>}
              <TableHead className="pr-5 text-right">Updated</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {ideas.map((i) => (
              <TableRow key={i.id} className="cursor-pointer" onClick={() => router.push(`/ideas/${i.id}`)}>
                <TableCell className="text-muted-foreground pl-5 font-mono text-xs">{i.id}</TableCell>
                <TableCell className="max-w-md whitespace-normal">
                  <Link href={`/ideas/${i.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>{i.title}</Link>
                  {i.visibility === "sensitive" && <Lock className="text-muted-foreground ml-1 inline size-3" aria-label="Sensitive" />}
                  <Meta i={i} showAction={showAction} />
                </TableCell>
                {showSubmitter && <TableCell className="text-sm">{i.submitter}</TableCell>}
                <TableCell><StatusBadge status={i.status} /></TableCell>
                {showScore && <TableCell className="text-right"><ScoreCell i={i} /></TableCell>}
                <TableCell className="text-muted-foreground pr-5 text-right text-xs">{fmtDate(i.updated_at)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="divide-y md:hidden">
        {ideas.map((i) => (
          <li key={i.id}>
            <Link href={`/ideas/${i.id}`} className="active:bg-muted block space-y-1.5 px-4 py-3">
              <div className="flex items-start justify-between gap-3">
                <span className="font-medium">{i.title}{i.visibility === "sensitive" && <Lock className="text-muted-foreground ml-1 inline size-3" aria-label="Sensitive" />}</span>
                {showScore && <span className="shrink-0 text-sm"><ScoreCell i={i} /></span>}
              </div>
              <div className="flex flex-wrap items-center gap-2"><StatusBadge status={i.status} /><span className="text-muted-foreground font-mono text-xs">{i.id}</span>
                {showSubmitter && <span className="text-muted-foreground text-xs">· {i.submitter}</span>}</div>
              <Meta i={i} showAction={showAction} />
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}
