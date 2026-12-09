"use client"

import Link from "next/link"
import { useParams, useSearchParams } from "next/navigation"
import { useCallback, useEffect, useRef, useState } from "react"
import { ArrowLeft, Check, History, Lock, PenLine, Rocket } from "lucide-react"

import { FileList } from "@/components/file-drop"
import { AIReportCard, type CoachSuggestion } from "@/components/idea/ai-report"
import { DecisionPanel } from "@/components/idea/decision-panel"
import { CommentsCard, HistoryCard } from "@/components/idea/discussion"
import { IdeaForm, ideaPayload, ideaValid, type IdeaFields } from "@/components/idea/idea-form"
import { ReviewsCard, RouteCard } from "@/components/idea/review-panel"
import { IdeaLinksCard } from "@/components/overlap/IdeaLinksCard"
import { StatusBadge } from "@/components/status-badge"
import { useSession } from "@/components/use-session"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { apiFetch, hasRole } from "@/lib/api"
import { deliveryApi, type Initiative } from "@/lib/delivery"
import { IDEA_TYPE_LABELS, MAIN_PATH, STATUS_HELP, fmtDate, ideaTypeStyle } from "@/lib/format"
import type { IdeaDetail, IdeaStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

const DETAIL_LABELS: Record<string, string> = {
  problem: "Problem", solution: "Proposed solution", affected_people: "Who is affected", evidence: "Evidence",
}

export default function IdeaPage() {
  const { id } = useParams<{ id: string }>()
  const search = useSearchParams()
  const { user } = useSession()
  const [d, setD] = useState<IdeaDetail | null>(null)
  const [initiative, setInitiative] = useState<Initiative | null>(null)
  const [error, setError] = useState("")
  const [showRevisions, setShowRevisions] = useState(false)
  const [coach, setCoach] = useState<CoachSuggestion | null>(null)
  const reviseRef = useRef<HTMLDivElement>(null)

  const load = useCallback(() => apiFetch<IdeaDetail>(`/api/ideas/${id}`).then(setD).catch((e) => setError(e.message)), [id])
  useEffect(() => {
    load()
    deliveryApi.initiatives().then((xs) => setInitiative(xs.find((x) => x.source_idea_ids.includes(id)) ?? null)).catch(() => {})
  }, [load, id])
  useEffect(() => {
    if (d?.evaluation?.status !== "pending") return
    const t = setTimeout(load, 1500)
    return () => clearTimeout(t)
  }, [d, load])

  if (error) return <Alert variant="destructive"><AlertTitle>Could not load {id}</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>
  if (!d || !user) return <p className="text-muted-foreground text-sm">Loading…</p>

  const isStaff = hasRole(user, "REV", "SME", "DEP", "LDR")
  const lastDecision = [...d.history].reverse().find((h) => h.kind === "status_changed" && h.note)
  const details = Object.entries(d.idea.details ?? {}).filter(([, v]) => v)
  const accept = (s: CoachSuggestion) => {
    setCoach(s)
    setTimeout(() => reviseRef.current?.scrollIntoView({ behavior: "smooth" }), 50)
  }

  return (
    <div className="space-y-6">
      <Link href={isStaff ? "/manager" : "/employee"} className="text-muted-foreground inline-flex items-center gap-1 text-sm hover:underline">
        <ArrowLeft className="size-4" /> Back
      </Link>
      {search.get("new") && d.idea.revision === 1 && (
        <Alert className="border-green-200 bg-green-50"><AlertTitle>Thanks! {d.idea.id} was submitted.</AlertTitle>
          <AlertDescription>See the AI&apos;s suggestions below while a reviewer picks it up.</AlertDescription></Alert>
      )}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-muted-foreground flex items-center gap-2 font-mono text-xs">
            {d.idea.id} · v{d.idea.revision}
            {d.idea.visibility === "sensitive" && <Badge variant="outline" className="font-sans"><Lock className="size-3" /> Sensitive</Badge>}
            {d.idea.idea_type && <Badge variant="outline" className={`font-sans ${ideaTypeStyle(d.idea.idea_type)}`}>{IDEA_TYPE_LABELS[d.idea.idea_type]}</Badge>}
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-[28px]">{d.idea.title}</h1>
          <div className="text-muted-foreground text-sm">{d.idea.department} · {d.idea.submitter} · {fmtDate(d.idea.created_at)}</div>
        </div>
        <div className="flex flex-col items-start gap-1 sm:items-end">
          <StatusBadge status={d.idea.status} className="px-3 py-1 text-sm" />
          <span className="text-muted-foreground text-xs">{STATUS_HELP[d.idea.status]}</span>
        </div>
      </div>
      <Stepper status={d.idea.status} />

      {d.is_submitter && lastDecision && (
        <Alert className={d.idea.status === "Needs Revision" ? "border-amber-200 bg-[#FFF4DA]" : ""}>
          <AlertTitle>Feedback from {lastDecision.actor} ({lastDecision.to_status})</AlertTitle>
          <AlertDescription>{lastDecision.note}</AlertDescription>
        </Alert>
      )}
      {initiative && (
        <Alert><Rocket /><AlertTitle>In delivery: {initiative.title}</AlertTitle>
          <AlertDescription>Owner {initiative.owner}. <Link className="underline" href={`/delivery/${initiative.id}`}>View progress</Link></AlertDescription></Alert>
      )}
      {d.idea.status === "Approved" && !initiative && (
        <Alert className="border-amber-200 bg-[#FFF4DA]"><AlertTitle>Approved. Next: assign an owner</AlertTitle>
          <AlertDescription>An approver does this in <Link className="underline" href="/delivery">Initiatives &amp; impact</Link>.</AlertDescription></Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="min-w-0 space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>The idea</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <Field label="Description">{d.idea.description}</Field>
              {d.idea.expected_impact && <Field label="Expected impact">{d.idea.expected_impact}</Field>}
              {details.map(([k, v]) => <Field key={k} label={DETAIL_LABELS[k] ?? k}>{v}</Field>)}
              {!!d.attachments?.length && (
                <div>
                  <div className="text-muted-foreground mb-1.5 text-xs font-medium tracking-wide uppercase">Attachments</div>
                  <FileList files={d.attachments} />
                </div>
              )}
              {d.revisions.length > 1 && (
                <div>
                  <Button variant="link" className="px-0" onClick={() => setShowRevisions(!showRevisions)}>
                    <History /> {showRevisions ? "Hide" : "Show"} {d.revisions.length} revisions
                  </Button>
                  {showRevisions && (
                    <div className="mt-2 space-y-3">
                      {[...d.revisions].reverse().map((r) => (
                        <div key={r.id} className="rounded-lg border p-3">
                          <div className="text-muted-foreground mb-1 text-xs">Revision {r.revision} · {r.author ?? ""} · {fmtDate(r.created_at)}{r.change_note && ` · “${r.change_note}”`}</div>
                          <div className="font-medium">{r.title}</div>
                          <p>{r.description}</p>
                          {r.expected_impact && <p className="text-muted-foreground mt-1">Impact: {r.expected_impact}</p>}
                          {Object.entries(r.details ?? {}).filter(([, v]) => v).map(([k, v]) => <p key={k} className="text-muted-foreground mt-1">{DETAIL_LABELS[k] ?? k}: {v}</p>)}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          {d.can_revise && (
            <div ref={reviseRef}>
              <ReviseCard key={coach ? JSON.stringify(coach) : "plain"} detail={d} coach={coach} onDone={(x) => { setCoach(null); setD(x) }} />
            </div>
          )}

          <AIReportCard evaluation={d.evaluation} evaluations={d.evaluations} ideaId={d.idea.id}
            canRerun={d.is_submitter || isStaff || hasRole(user, "ADM")} canAccept={d.can_revise} onAccept={accept} onChanged={load} />
          <ReviewsCard detail={d} onChanged={setD} />
          <IdeaLinksCard ideaId={d.idea.id} isReviewer={hasRole(user, "REV")} />
          <CommentsCard ideaId={d.idea.id} comments={d.comments} onPosted={load} />
        </div>
        <div className="space-y-6 lg:sticky lg:top-6 lg:self-start">
          <DecisionPanel detail={d} onChanged={setD} />
          <RouteCard detail={d} onChanged={setD} />
          <HistoryCard history={d.history} />
        </div>
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <div><div className="text-muted-foreground mb-1 text-xs font-medium uppercase">{label}</div><p className="whitespace-pre-wrap">{children}</p></div>
}

function Stepper({ status }: { status: IdeaStatus }) {
  const off = ["Rejected", "Parked", "Withdrawn", "Needs Revision"].includes(status)
  const idx = MAIN_PATH.indexOf(status)
  return (
    <div className="bg-card -mx-4 overflow-x-auto border-y px-4 py-4 sm:mx-0 sm:rounded-xl sm:border sm:px-5">
      <ol className="flex min-w-max items-center" aria-label="Progress">
        {MAIN_PATH.map((s, n) => {
          const done = idx >= 0 && n < idx, now = n === idx
          return (
            <li key={s} className="flex items-center" aria-current={now ? "step" : undefined}>
              <span className="flex items-center gap-2">
                <span className={cn("grid size-6 place-items-center rounded-full text-[11px] font-semibold",
                  done && "bg-success text-white", now && "bg-brand text-navy ring-4 ring-orange-100", !done && !now && "bg-muted text-muted-foreground")}>
                  {done ? <Check className="size-3.5" /> : n + 1}
                </span>
                <span className={cn("text-xs whitespace-nowrap", now ? "font-semibold" : "text-muted-foreground")}>{s}</span>
              </span>
              {n < MAIN_PATH.length - 1 && <span className={cn("mx-3 h-px w-8", done ? "bg-success" : "bg-border")} aria-hidden />}
            </li>
          )
        })}
        {off && <li className="ml-4"><StatusBadge status={status} /></li>}
      </ol>
    </div>
  )
}

function ReviseCard({ detail, coach, onDone }: { detail: IdeaDetail; coach: CoachSuggestion | null; onDone: (d: IdeaDetail) => void }) {
  const i = detail.idea
  const [value, setValue] = useState<IdeaFields>({
    title: coach?.title ?? i.title, department: i.department, description: i.description,
    expected_impact: i.expected_impact,
    details: { ...(i.details ?? {}), ...(coach ? { problem: coach.problem, solution: coach.solution } : {}) },
    visibility: i.visibility === "sensitive" ? "sensitive" : "normal",
    idea_type: i.idea_type ?? "",
  })
  const [note, setNote] = useState(coach ? "Accepted AI coach suggestions (edited)" : "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const questions = detail.evaluation?.report?.improvements.clarifying_questions ?? []
  const resubmit = i.status === "Needs Revision"

  const save = async () => {
    setBusy(true)
    setError("")
    try {
      onDone(await apiFetch<IdeaDetail>(`/api/ideas/${i.id}`, {
        method: "PUT", body: JSON.stringify({ ...ideaPayload(value), change_note: note || null }),
      }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className={resubmit || coach ? "border-amber-300" : ""}>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><PenLine className="size-5" /> {resubmit ? "Revise and resubmit" : coach ? "Accept AI suggestions" : "Edit before review"}</CardTitle>
        <CardDescription>Saves as version {i.revision + 1}. The AI re-assesses it.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {questions.length > 0 && (
          <Alert><AlertTitle>Questions worth answering</AlertTitle>
            <AlertDescription><ul className="list-disc pl-5">{questions.map((q) => <li key={q}>{q}</li>)}</ul></AlertDescription></Alert>
        )}
        <IdeaForm value={value} onChange={setValue} showSimilar={false} />
        <div className="space-y-2">
          <Label htmlFor="note">What changed? (optional)</Label>
          <Input id="note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Named the pilot team and added a baseline" />
        </div>
      </CardContent>
      <CardFooter className="justify-end gap-3">
        {error && <span className="text-destructive text-sm">{error}</span>}
        <Button onClick={save} disabled={!ideaValid(value) || busy}>{busy ? "Saving…" : resubmit ? "Resubmit" : "Save new revision"}</Button>
      </CardFooter>
    </Card>
  )
}
