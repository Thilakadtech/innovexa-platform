"use client"

import Link from "next/link"
import { useState } from "react"
import { Link2, Loader2, Target, Users } from "lucide-react"

import { ProblemPicker } from "@/components/problem/problem-picker"
import { SeverityBadge, ValidationBadge } from "@/components/problem/badges"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { apiFetch } from "@/lib/api"
import type { IdeaProblems } from "@/lib/problems"
import type { IdeaDetail } from "@/lib/types"

/** The problem statement(s) an idea solves. Ideas from before the problem-first flow show "no linked problem". */
export function IdeaProblemsCard({ ideaId, problems, onChanged }: { ideaId: string; problems?: IdeaProblems; onChanged: (d: IdeaDetail) => void }) {
  const [open, setOpen] = useState(false)
  const [pick, setPick] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  if (!problems) return null
  const save = async () => {
    setBusy(true); setError("")
    try {
      const d = await apiFetch<IdeaDetail>(`/api/ideas/${ideaId}/problems`, { method: "POST", body: JSON.stringify({ problem_ids: pick }) })
      setOpen(false); setPick([]); onChanged(d)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const none = problems.items.length === 0
  return (
    <Card className="gap-3 py-5">
      <CardHeader className="px-5 sm:px-6">
        <CardTitle className="flex items-center gap-2 text-base"><Target className="text-brand size-4" /> {problems.items.length > 1 ? "Problems this idea solves" : "Problem this idea solves"}</CardTitle>
        <CardDescription>
          {none ? "This idea was shared before ideas started from a problem statement, so no problem is linked. The AI judged the problem from the idea's own words."
            : "The AI scores the idea against these problems and their evidence. Evidence counts more once an authorised person validates the problem."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 px-5 sm:px-6">
        {problems.items.map((p) => (
          <Link key={p.id} href={`/problems/${p.id}`} className="hover:bg-muted/40 block rounded-xl border p-4 transition-colors">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{p.title}</span>
              <span className="text-muted-foreground text-xs">{p.id} · {p.department}</span>
              <ValidationBadge status={p.validation_status} /><SeverityBadge level={p.severity} />
            </div>
            <p className="mt-1 line-clamp-2 text-sm">{p.statement}</p>
            <div className="text-muted-foreground mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
              {p.frequency && <span>How often: {p.frequency}</span>}
              <span className="inline-flex items-center gap-1"><Users className="size-3" /> {p.supporters} also have it</span>
              <span>{p.idea_count} idea{p.idea_count === 1 ? "" : "s"} for this problem</span>
              {p.validated_by && <span>Validated by {p.validated_by}</span>}
            </div>
          </Link>
        ))}
        {problems.hidden > 0 && <p className="text-muted-foreground text-xs">{problems.hidden} more linked problem{problems.hidden === 1 ? " is" : "s are"} visible only to its department.</p>}
        {problems.can_link && (
          <Button variant="outline" size="sm" onClick={() => setOpen(true)}><Link2 /> {none ? "Link a problem statement" : "Link another problem"}</Button>
        )}
      </CardContent>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl rounded-2xl">
          <DialogHeader>
            <DialogTitle>Link problem statements</DialogTitle>
            <DialogDescription>Pick the problems this idea solves. The idea is re-assessed against them and their evidence.</DialogDescription>
          </DialogHeader>
          <ProblemPicker value={pick} onChange={setPick} newHref="/problems/new" />
          {error && <p className="text-destructive text-sm">{error}</p>}
          <DialogFooter>
            <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
            <Button onClick={save} disabled={busy || !pick.length}>{busy && <Loader2 className="animate-spin" />} Link {pick.length || ""}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  )
}
