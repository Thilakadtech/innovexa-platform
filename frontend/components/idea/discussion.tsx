"use client"

import { useState } from "react"
import { Bot, MessageSquare, Send } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import type { Comment, HistoryEvent } from "@/lib/types"
import { cn } from "@/lib/utils"

export function CommentsCard({ ideaId, comments, onPosted }: { ideaId: string; comments: Comment[]; onPosted: () => void }) {
  const [body, setBody] = useState("")
  const [busy, setBusy] = useState(false)
  const post = async () => {
    setBusy(true)
    try {
      await apiFetch(`/api/ideas/${ideaId}/comments`, { method: "POST", body: JSON.stringify({ body }) })
      setBody("")
      onPosted()
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><MessageSquare className="size-5" /> Discussion</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {!comments.length && <p className="text-muted-foreground text-sm">No comments yet.</p>}
        {comments.map((c) => (
          <div key={c.id} className={cn("rounded-lg border p-3", c.role !== "Employee" && "bg-accent/40")}>
            <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
              <span className="font-medium">{c.author}</span>
              <Badge variant="outline">{c.role}</Badge>
              <span className="text-muted-foreground">rev {c.revision} · {fmtDate(c.created_at)}</span>
            </div>
            <p className="text-sm whitespace-pre-wrap">{c.body}</p>
          </div>
        ))}
        <div className="space-y-2">
          <Textarea rows={3} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Add a comment or question…" />
          <div className="flex justify-end"><Button size="sm" onClick={post} disabled={!body.trim() || busy}><Send /> Post</Button></div>
        </div>
      </CardContent>
    </Card>
  )
}

const KIND_LABEL: Record<string, string> = {
  submitted: "Submitted", revised: "Revised", evaluated: "AI assessment", status_changed: "Status changed",
  routing: "Routing confirmed", review: "Review", link: "Link", ownership: "Ownership", milestone: "Milestone",
  verification: "Impact evidence", policy_changed: "Policy changed", profile_changed: "Company profile changed", access: "Access",
}

export function HistoryCard({ history }: { history: HistoryEvent[] }) {
  return (
    <Card>
      <CardHeader><CardTitle>History</CardTitle></CardHeader>
      <CardContent>
        <ol className="relative space-y-4 border-l pl-5">
          {[...history].reverse().map((h) => (
            <li key={h.id} className="relative">
              <span className={cn("absolute -left-[25px] top-1 grid size-3 place-items-center rounded-full border-2 border-background",
                h.kind === "evaluated" ? "bg-indigo-400" : h.kind === "status_changed" ? "bg-primary" : "bg-slate-400")} />
              <div className="text-xs text-muted-foreground">{fmtDate(h.created_at)} · rev {h.revision}</div>
              <div className="text-sm">
                <span className="font-medium">{KIND_LABEL[h.kind] ?? h.kind}</span>
                {h.kind === "status_changed" && <> {h.from_status} → <span className="font-medium">{h.to_status}</span></>}
                <span className="text-muted-foreground"> by {(h.actor === "Innovexa AI" || h.actor === "IdeaLoop AI") ? <><Bot className="inline size-3" /> AI</> : h.actor}</span>
              </div>
              {h.note && <p className="text-muted-foreground mt-0.5 text-sm">{h.note}</p>}
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}
