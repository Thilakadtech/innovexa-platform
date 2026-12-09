"use client"

import { useState } from "react"
import { Ban, CheckCircle2, Eye, Flag, PauseCircle, PenLine, Send, ShieldCheck, Undo2, XCircle } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import type { Action, IdeaDetail, IdeaStatus } from "@/lib/types"

const ICON: Partial<Record<IdeaStatus, React.ElementType>> = {
  "Under Review": Eye, "Decision Pending": Send, Approved: CheckCircle2, Rejected: XCircle, Parked: PauseCircle,
  "Needs Revision": PenLine, Withdrawn: Undo2, Closed: Flag,
}
const HINT: Partial<Record<IdeaStatus, string>> = {
  Approved: "Explain the scope you are approving (e.g. a pilot). Recorded with the policy version.",
  Rejected: "Explain why. The contributor can submit a new, linked proposal.",
  Parked: "Not now. Say why and when it could be revisited.",
  "Needs Revision": "Tell the contributor exactly what to clarify or change.",
  Withdrawn: "Your idea stays discoverable; nothing is deleted.",
  Closed: "Record the outcome and lessons learned.",
}

/** Human actions on the idea. Every button comes from the server, which also explains disabled ones. */
export function DecisionPanel({ detail, onChanged }: { detail: IdeaDetail; onChanged: (d: IdeaDetail) => void }) {
  const [target, setTarget] = useState<Action | null>(null)
  const [reason, setReason] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const acts = detail.actions

  const submit = async (a: Action, why: string) => {
    setBusy(true)
    setError("")
    try {
      const d = await apiFetch<IdeaDetail>(`/api/ideas/${detail.idea.id}/transition`, {
        method: "POST", body: JSON.stringify({ to_status: a.to, reason: why || null }),
      })
      setTarget(null)
      setReason("")
      onChanged(d)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!acts.length) return null
  const decision = detail.idea.status === "Decision Pending"
  return (
    <Card className="border-primary/30">
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><ShieldCheck className="text-primary size-5" /> {decision ? "Decision" : "Actions"}</CardTitle>
        <CardDescription>Only people approve, reject, park or request revisions. The AI score triggers nothing.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {acts.map((a) => {
          const Icon = ICON[a.to] ?? Ban
          return (
            <div key={a.to}>
              <Button variant={a.to === "Approved" ? "default" : "outline"} className="w-full justify-start" disabled={busy || !a.enabled}
                onClick={() => (a.reason_required ? setTarget(a) : submit(a, ""))}>
                <Icon /> {a.label}
              </Button>
              {!a.enabled && a.why && <p className="text-muted-foreground mt-1 text-xs">{a.why}</p>}
            </div>
          )
        })}
        {error && !target && <p className="text-destructive text-sm">{error}</p>}
      </CardContent>
      <Dialog open={!!target} onOpenChange={(o) => !o && setTarget(null)}>
        <DialogContent>
          {target && (
            <>
              <DialogHeader>
                <DialogTitle>{target.label}: {detail.idea.id}</DialogTitle>
                <DialogDescription>{HINT[target.to]} The contributor will see this.</DialogDescription>
              </DialogHeader>
              <div className="space-y-2">
                <Label htmlFor="reason">Reason (required)</Label>
                <Textarea id="reason" rows={4} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus />
              </div>
              {error && <p className="text-destructive text-sm">{error}</p>}
              <DialogFooter>
                <Button variant="ghost" onClick={() => setTarget(null)}>Cancel</Button>
                <Button disabled={busy || !reason.trim()} onClick={() => submit(target, reason)}>Confirm</Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </Card>
  )
}
