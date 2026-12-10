"use client"

import Link from "next/link"
import { useParams, useSearchParams } from "next/navigation"
import { useCallback, useEffect, useRef, useState } from "react"
import {
  ArrowLeft, Building2, CalendarDays, Check, ChevronDown, ChevronRight, CircleSlash, History, Hourglass, Loader2, Lock,
  MessageSquareQuote, Paperclip, PartyPopper, PenLine, Rocket, Sparkles, TrendingUp, Users,
} from "lucide-react"

import { FileList } from "@/components/file-drop"
import { AIReportCard, type CoachSuggestion } from "@/components/idea/ai-report"
import { canValidateProblem } from "@/components/idea/assessment-sections"
import { DecisionPanel } from "@/components/idea/decision-panel"
import { MaturityCard, ProgrammeCard } from "@/components/idea/innovation-card"
import { ValueCard } from "@/components/idea/value-card"
import { CommentsCard, HistoryCard } from "@/components/idea/discussion"
import { IdeaForm, ideaPayload, ideaValid, type IdeaFields } from "@/components/idea/idea-form"
import { ReviewsCard, RouteCard } from "@/components/idea/review-panel"
import { IdeaLinksCard } from "@/components/overlap/IdeaLinksCard"
import { IdeaProblemsCard } from "@/components/problem/idea-problems-card"
import { StatusBadge } from "@/components/status-badge"
import { useSession } from "@/components/use-session"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { apiFetch, hasRole } from "@/lib/api"
import { deliveryApi, type Initiative } from "@/lib/delivery"
import { IDEA_TYPE_LABELS, STATUS_HELP, fmtDate, ideaTypeStyle } from "@/lib/format"
import type { IdeaDetail, IdeaStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

const DETAIL_LABELS: Record<string, string> = {
  problem: "Problem", solution: "Proposed solution", affected_people: "Who is affected", evidence: "Evidence",
  technical_approach: "Design or technical approach", completed_work: "Already done", remaining_work: "What remains",
  technologies: "Technologies used", poc_description: "The POC or solution", what_works: "What works today",
  demo_link: "Demo link", repo_link: "Repository link", tested: "What has been tested", test_results: "Test results",
  limitations: "Known limitations", effort_invested: "Effort invested", results: "Results or observations",
  deployment_status: "Deployment status", adoption: "Users and adoption", measured_results: "Measured results (owner-reported)",
  risks_dependencies: "Risks and dependencies", security_notes: "Security and customer data",
}
const GROWTH_LABELS: Record<string, string> = {
  target_customer: "Who it is for", market_opportunity: "Why there is demand", revenue_model: "How it earns revenue",
}

const PHASES: { label: string; statuses: IdeaStatus[] }[] = [
  { label: "Submitted", statuses: ["Submitted"] },
  { label: "Review", statuses: ["Under Review", "Needs Revision"] },
  { label: "Decision", statuses: ["Decision Pending"] },
  { label: "Approved", statuses: ["Approved"] },
  { label: "Delivery", statuses: ["In Implementation", "Implemented"] },
  { label: "Impact", statuses: ["Impact Verified", "Closed"] },
]
const STOPPED: IdeaStatus[] = ["Rejected", "Parked", "Withdrawn"]

const norm = (t?: string | null) => (t ?? "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim()
/** Hide extra fields that only repeat the description or title (common when AI or a document filled them). */
function distinct(details: [string, string][], description: string, title: string) {
  const seen = [norm(description), norm(title)]
  return details.filter(([, v]) => {
    const n = norm(v)
    if (!n || seen.some((x) => x && (x === n || x.startsWith(n) || n.startsWith(x)))) return false
    seen.push(n)
    return true
  })
}

function initials(name: string) {
  return name.split(/[ ,]+/).filter(Boolean).map((p) => p[0]).join("").slice(0, 2).toUpperCase()
}

export default function IdeaPage() {
  const { id } = useParams<{ id: string }>()
  const search = useSearchParams()
  const { user } = useSession()
  const [d, setD] = useState<IdeaDetail | null>(null)
  const [initiative, setInitiative] = useState<Initiative | null>(null)
  const [error, setError] = useState("")
  const [coach, setCoach] = useState<CoachSuggestion | null>(null)
  const [editing, setEditing] = useState(false)
  const [tab, setTab] = useState(() => search.get("tab") ?? "overview")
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
  if (!d || !user) return <PageSkeleton />

  const i = d.idea
  const isStaff = hasRole(user, "REV", "SME", "DEP", "LDR")
  const lastDecision = [...d.history].reverse().find((h) => h.kind === "status_changed" && h.note)
  const details = distinct(Object.entries(i.details ?? {}).filter(([k, v]) => v && DETAIL_LABELS[k]) as [string, string][], i.description, i.title)
  const growth = Object.entries(i.details ?? {}).filter(([k, v]) => v && GROWTH_LABELS[k]) as [string, string][]
  const pendingReviews = d.reviews.filter((r) => r.status !== "submitted").length
  const startEdit = (s: CoachSuggestion | null) => {
    setCoach(s)
    setEditing(true)
    setTab("overview")
    setTimeout(() => reviseRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60)
  }

  return (
    <div className="space-y-5">
      <nav aria-label="Breadcrumb" className="text-muted-foreground flex items-center gap-1.5 text-sm">
        <Link href={d.is_submitter ? "/employee" : isStaff ? "/manager" : "/ideas"} className="hover:text-navy inline-flex items-center gap-1">
          <ArrowLeft className="size-4" /> {d.is_submitter ? "My ideas" : isStaff ? "Review queue" : "Ideas"}
        </Link>
        <ChevronRight className="size-3.5" aria-hidden />
        <span className="font-mono text-xs">{i.id}</span>
      </nav>

      {search.get("new") && i.revision === 1 && (
        <div role="status" className="hero-navy relative flex flex-col gap-3 overflow-hidden rounded-2xl p-5 text-white sm:flex-row sm:items-center">
          <span className="bg-brand text-navy grid size-11 shrink-0 place-items-center rounded-xl motion-safe:animate-in motion-safe:zoom-in-50 motion-safe:duration-500"><PartyPopper className="size-5" aria-hidden /></span>
          <span className="flex-1"><span className="block text-lg font-semibold">Thanks, your idea is in.</span>
            <span className="block text-sm text-white/75">AI has scored it (see the AI tab). A reviewer will pick it up next, and you&apos;ll see every step here.</span></span>
        </div>
      )}

      {/* Header */}
      <header className="bg-card rounded-2xl border p-5 shadow-xs sm:p-6">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={i.status} className="px-2.5 py-0.5 text-xs font-semibold" />
              {i.idea_type && <Badge variant="outline" className={ideaTypeStyle(i.idea_type)}>{IDEA_TYPE_LABELS[i.idea_type]}</Badge>}
              {i.visibility === "sensitive" && <Badge variant="outline"><Lock className="size-3" /> Sensitive</Badge>}
            </div>
            <h1 className="text-navy text-2xl leading-tight font-semibold tracking-tight text-balance sm:text-3xl">{i.title}</h1>
            <div className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm">
              <span className="flex items-center gap-2">
                <span className="bg-navy grid size-6 place-items-center rounded-full text-[10px] font-semibold text-white" aria-hidden>{initials(i.submitter)}</span>
                <span className="text-foreground font-medium">{i.submitter}</span>
              </span>
              <span className="flex items-center gap-1.5"><Building2 className="size-4" aria-hidden />{i.department}</span>
              <span className="flex items-center gap-1.5"><CalendarDays className="size-4" aria-hidden />{fmtDate(i.created_at)}</span>
              {i.revision > 1 && <span className="flex items-center gap-1.5"><History className="size-4" aria-hidden />Version {i.revision}</span>}
            </div>
          </div>
          <ScoreGlance detail={d} onOpen={() => setTab("ai")} />
        </div>
        <ProgressTracker status={i.status} />
      </header>

      {/* What needs attention now */}
      {d.is_submitter && lastDecision && (
        <div className={cn("rounded-xl border px-4 py-3 text-sm", i.status === "Needs Revision" ? "border-amber-200 bg-[#FFF4DA]" : "bg-card")}>
          <div className="flex items-center gap-2 font-semibold"><MessageSquareQuote className="size-4" aria-hidden /> {lastDecision.actor} · {lastDecision.to_status}</div>
          <p className="mt-1">{lastDecision.note}</p>
          {i.status === "Needs Revision" && d.can_revise && !editing && (
            <Button size="sm" className="mt-3" onClick={() => startEdit(null)}><PenLine /> Update my idea</Button>
          )}
        </div>
      )}
      {initiative && (
        <Link href={`/delivery/${initiative.id}`} className="bg-card hover:border-brand flex items-center gap-3 rounded-xl border px-4 py-3 text-sm transition-colors">
          <Rocket className="text-teal size-5 shrink-0" aria-hidden />
          <span className="flex-1"><span className="font-semibold">In delivery:</span> {initiative.title} · owner {initiative.owner}</span>
          <ChevronRight className="text-muted-foreground size-4" aria-hidden />
        </Link>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        {/* Side column first on phones: what you can do comes before the detail */}
        <aside className="no-scrollbar order-first space-y-4 lg:order-last lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:self-start lg:overflow-y-auto lg:pb-4">
          <NextStep detail={d} onChanged={setD} onEdit={() => startEdit(null)} editing={editing} />
          <div className="hidden space-y-4 lg:block"><RouteCard detail={d} onChanged={setD} /></div>
        </aside>

        <div className="min-w-0">
          <Tabs value={tab} onValueChange={setTab} className="gap-5">
            {/* Tabs stay in view while reading a long section; the header and next step scroll away / stay on the side. */}
            <div className="bg-background/95 sticky top-14 z-20 -mx-1 flex items-center gap-3 px-1 backdrop-blur lg:top-16">
            <TabsList className="bg-transparent h-auto w-full min-w-0 justify-start gap-1 overflow-x-auto overflow-y-hidden no-scrollbar rounded-none border-b p-0">
              {[
                ["overview", "Overview", null],
                ["ai", "AI", d.evaluation?.status === "pending" ? "…" : null],
                ...(d.innovation?.programme ? [["programme", "Programme", d.innovation.programme.can_decide && !d.innovation.programme.decisions.length ? "!" : null]] : []),
                ["reviews", "Reviews", pendingReviews || null],
                ["discussion", "Discussion", d.comments.length || null],
                ["activity", "Activity", null],
              ].map(([v, label, n]) => (
                <TabsTrigger key={v as string} value={v as string}
                  className="data-[state=active]:border-brand data-[state=active]:text-navy text-muted-foreground h-10 flex-1 rounded-none sm:flex-none border-0 border-b-2 border-transparent px-2 text-[13px] font-medium sm:px-3 sm:text-sm data-[state=active]:bg-transparent data-[state=active]:shadow-none">
                  {label}{n != null && <span className="bg-muted text-muted-foreground ml-1.5 rounded-full px-1.5 text-[11px] tabular-nums">{n}</span>}
                </TabsTrigger>
              ))}
            </TabsList>
            {d.evaluation?.weighted_score != null && (
              <button type="button" onClick={() => setTab("ai")} className="text-muted-foreground hover:text-navy hidden shrink-0 items-center gap-1.5 text-xs whitespace-nowrap sm:flex" title="AI score">
                <span className="max-w-48 truncate">{i.title}</span>
                <span className="text-navy rounded-full border px-2 py-0.5 font-semibold tabular-nums">{Math.round(d.evaluation.weighted_score)}</span>
              </button>
            )}
            </div>

            <TabsContent value="overview" className="space-y-5">
              {editing && d.can_revise && (
                <div ref={reviseRef} className="scroll-mt-6">
                  <ReviseCard key={coach ? JSON.stringify(coach) : "plain"} detail={d} coach={coach}
                    onCancel={() => { setEditing(false); setCoach(null) }}
                    onDone={(x) => { setCoach(null); setEditing(false); setD(x) }} />
                </div>
              )}
              <IdeaProblemsCard ideaId={i.id} problems={d.problems} onChanged={setD} />
              <Card className="gap-0 py-0">
                <CardContent className="space-y-5 p-5 sm:p-6">
                  <p className="text-[15px] leading-relaxed whitespace-pre-wrap">{i.description}</p>
                  {i.expected_impact && (
                    <div className="flex gap-3 rounded-xl bg-[#E6F8F6] p-4">
                      <TrendingUp className="mt-0.5 size-5 shrink-0 text-[#0B5F57]" aria-hidden />
                      <div><div className="text-sm font-semibold text-[#0B5F57]">Expected impact</div>
                        <p className="mt-0.5 text-sm whitespace-pre-wrap">{i.expected_impact}</p></div>
                    </div>
                  )}
                  {details.length > 0 && (
                    <dl className="grid gap-4 sm:grid-cols-2">
                      {details.map(([k, v]) => (
                        <div key={k} className="rounded-xl border p-4">
                          <dt className="text-muted-foreground text-sm font-medium">{DETAIL_LABELS[k]}</dt>
                          <dd className="mt-1 text-sm whitespace-pre-wrap">{v}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  {growth.length > 0 && (
                    <div className="rounded-xl border border-dashed p-4">
                      <div className="mb-2 text-sm font-semibold">Business case</div>
                      <dl className="grid gap-3 sm:grid-cols-3">
                        {growth.map(([k, v]) => <div key={k}><dt className="text-muted-foreground text-xs">{GROWTH_LABELS[k]}</dt><dd className="text-sm">{v}</dd></div>)}
                      </dl>
                    </div>
                  )}
                </CardContent>
              </Card>
              <ValueCard value={d.value} pending={d.evaluation?.status === "pending"} />
              {d.innovation && (d.innovation.maturity_stage || d.innovation.programme || d.innovation.contributors.length > 1) && <MaturityCard detail={d} onChanged={load} />}
              {!!d.attachments?.length && (
                <Card className="gap-3 py-5">
                  <CardHeader className="px-5 sm:px-6"><CardTitle className="flex items-center gap-2 text-base"><Paperclip className="size-4" /> Attachments
                    <span className="text-muted-foreground text-sm font-normal">({d.attachments.length})</span></CardTitle></CardHeader>
                  <CardContent className="px-5 sm:px-6"><FileList files={d.attachments} /></CardContent>
                </Card>
              )}
              <div className="lg:hidden"><RouteCard detail={d} onChanged={setD} /></div>
              <IdeaLinksCard ideaId={i.id} isReviewer={hasRole(user, "REV")} />
            </TabsContent>

            <TabsContent value="ai">
              <AIReportCard evidence={d.evidence} evidenceByEval={d.evidence_by_eval} validations={d.validations}
                canValidate={canValidateProblem(d, user.roles ?? [])}
                original={{ title: i.title, problem: i.details?.problem ?? "", solution: i.details?.solution ?? "" }}
                evaluation={d.evaluation} evaluations={d.evaluations} ideaId={i.id}
                canRerun={d.is_submitter || isStaff || hasRole(user, "ADM")} canAccept={d.can_revise} onAccept={startEdit} onChanged={load} />
            </TabsContent>

            <TabsContent value="programme">
              <ProgrammeCard detail={d} onChanged={load} />
            </TabsContent>

            <TabsContent value="reviews" className="space-y-5">
              {d.reviews.length || d.decisions.length ? <ReviewsCard detail={d} onChanged={setD} /> : (
                <Empty icon={Users} title="No reviews yet" text="A reviewer adds department and specialist reviews when triaging the idea." />
              )}
            </TabsContent>

            <TabsContent value="discussion">
              <CommentsCard ideaId={i.id} comments={d.comments} onPosted={load} />
            </TabsContent>

            <TabsContent value="activity" className="space-y-5">
              <HistoryCard history={d.history} />
              {d.revisions.length > 1 && <Versions revisions={d.revisions} />}
            </TabsContent>
          </Tabs>
        </div>
      </div>
    </div>
  )
}

function Empty({ icon: Icon, title, text }: { icon: React.ElementType; title: string; text: string }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed px-6 py-12 text-center">
      <span className="bg-muted text-muted-foreground grid size-11 place-items-center rounded-full"><Icon className="size-5" /></span>
      <div className="font-semibold">{title}</div>
      <p className="text-muted-foreground max-w-sm text-sm">{text}</p>
    </div>
  )
}

function PageSkeleton() {
  return (
    <div className="space-y-5" aria-busy="true" aria-label="Loading idea">
      <div className="bg-muted h-4 w-40 animate-pulse rounded" />
      <div className="bg-card space-y-4 rounded-2xl border p-6">
        <div className="bg-muted h-5 w-32 animate-pulse rounded" />
        <div className="bg-muted h-8 w-3/4 animate-pulse rounded" />
        <div className="bg-muted h-4 w-1/2 animate-pulse rounded" />
      </div>
      <div className="bg-muted h-64 animate-pulse rounded-2xl" />
    </div>
  )
}

/** Six phases that always fit: no sideways scrolling. Stopped ideas show why instead. */
function ProgressTracker({ status }: { status: IdeaStatus }) {
  const stopped = STOPPED.includes(status)
  const idx = PHASES.findIndex((p) => p.statuses.includes(status))
  if (stopped) {
    return (
      <div className="bg-muted/60 mt-5 flex items-center gap-2 rounded-xl px-4 py-3 text-sm">
        <CircleSlash className="text-muted-foreground size-4" aria-hidden />
        <span><span className="font-semibold">{status}.</span> {STATUS_HELP[status]}</span>
      </div>
    )
  }
  return (
    <div className="mt-6">
      <ol className="grid grid-cols-6 gap-1.5" aria-label="Progress">
        {PHASES.map((p, n) => {
          const done = n < idx, now = n === idx
          return (
            <li key={p.label} aria-current={now ? "step" : undefined} className="min-w-0">
              <div className={cn("h-1.5 rounded-full", done ? "bg-success" : now ? "bg-brand" : "bg-muted")} />
              <div className={cn("mt-2 hidden items-center gap-1 truncate text-xs sm:flex", now ? "text-navy font-semibold" : done ? "text-foreground" : "text-muted-foreground")}>
                {done && <Check className="text-success size-3.5 shrink-0" aria-hidden />}{p.label}
              </div>
              <span className="sr-only">{p.label}{done ? " (done)" : now ? " (current)" : ""}</span>
            </li>
          )
        })}
      </ol>
      <p className="text-muted-foreground mt-2 text-sm sm:mt-3">
        <span className="text-navy font-semibold sm:hidden">{PHASES[idx]?.label}: </span>{STATUS_HELP[status]}
      </p>
    </div>
  )
}

/** The AI result in one glance; details live in the AI tab. */
function ScoreGlance({ detail, onOpen }: { detail: IdeaDetail; onOpen: () => void }) {
  const ev = detail.evaluation
  const pct = ev?.weighted_score ?? 0
  const ring = ev?.complete ? (pct >= 70 ? "#15803D" : pct >= 55 ? "#B45309" : "#DC2626") : "#94A3B8"
  return (
    <button type="button" onClick={onOpen}
      className="hover:border-brand focus-visible:ring-ring group flex w-full shrink-0 cursor-pointer items-center gap-4 rounded-xl border p-3 text-left transition-colors focus-visible:ring-2 focus-visible:outline-none lg:w-64">
      <div className="relative grid size-16 shrink-0 place-items-center">
        <svg viewBox="0 0 36 36" className="absolute inset-0 -rotate-90" aria-hidden>
          <circle cx="18" cy="18" r="15.5" fill="none" stroke="#E2E8F0" strokeWidth="3" />
          {ev?.status === "done" && ev.complete && (
            <circle cx="18" cy="18" r="15.5" fill="none" stroke={ring} strokeWidth="3" strokeLinecap="round"
              strokeDasharray={`${(pct / 100) * 97.4} 97.4`} />
          )}
        </svg>
        {ev?.status === "pending" ? <Loader2 className="text-muted-foreground size-5 animate-spin" />
          : <span className="text-navy text-lg font-bold tabular-nums">{ev?.status === "done" && ev.complete ? Math.round(pct) : "–"}</span>}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1 text-sm font-semibold"><Sparkles className="text-brand size-4" aria-hidden /> AI score</div>
        <div className="text-muted-foreground text-xs leading-snug">
          {!ev ? "Not assessed yet" : ev.status === "pending" ? "Assessing…" : ev.status === "failed" ? "AI unavailable"
            : ev.complete ? `out of 100 · ${ev.report?.confidence ?? ""} confidence` : "Incomplete: some criteria unknown"}
        </div>
        <div className="text-navy mt-1 text-xs font-medium group-hover:underline">See assessment</div>
      </div>
    </button>
  )
}

/** The caller's next step: role-specific actions from the server, or who the idea is waiting on. */
function NextStep({ detail, onChanged, onEdit, editing }: { detail: IdeaDetail; onChanged: (d: IdeaDetail) => void; onEdit: () => void; editing: boolean }) {
  // Real decisions get the prominent panel; a contributor who is only waiting sees what happens next.
  const decides = detail.actions.some((a) => a.to !== "Withdrawn" && a.enabled)
  const enabled = detail.actions.filter((a) => a.enabled)
  if (decides) return (
    <div className="space-y-3">
      <DecisionPanel detail={detail} onChanged={onChanged} />
      {detail.can_revise && !editing && <Button variant="outline" className="w-full" onClick={onEdit}><PenLine /> Edit idea</Button>}
    </div>
  )
  return (
    <Card className="gap-3 py-5">
      <CardHeader className="px-5"><CardTitle className="flex items-center gap-2 text-base"><Hourglass className="text-brand size-4" /> What happens next</CardTitle></CardHeader>
      <CardContent className="space-y-4 px-5">
        <p className="text-muted-foreground text-sm">{STATUS_HELP[detail.idea.status]}.</p>
        {detail.manager && ["Submitted", "Under Review", "Needs Revision"].includes(detail.idea.status) && (
          <p className="text-sm">Reviewer and approver: <span className="font-medium">{detail.manager.name}</span>
            <span className="text-muted-foreground"> · {detail.manager.title || "reporting manager"}</span></p>
        )}
        {detail.initiative && detail.is_submitter && detail.initiative.owner_id && (
          <Button asChild variant="outline" className="w-full"><Link href={`/delivery/${detail.initiative.id}`}><Rocket /> Open your project</Link></Button>
        )}
        {(detail.can_revise || enabled.length > 0) && (
          <div className="space-y-1 border-t pt-3">
            {detail.can_revise && !editing && <Button variant="ghost" className="w-full justify-start" onClick={onEdit}><PenLine /> Edit idea</Button>}
            {enabled.length > 0 && <DecisionPanel detail={{ ...detail, actions: enabled }} onChanged={onChanged} bare />}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function Versions({ revisions }: { revisions: IdeaDetail["revisions"] }) {
  return (
    <Card className="gap-3">
      <CardHeader><CardTitle className="text-base">Versions</CardTitle><CardDescription>Every version is kept. The newest is first.</CardDescription></CardHeader>
      <CardContent className="space-y-3">
        {[...revisions].reverse().map((r) => (
          <details key={r.id} className="group rounded-xl border">
            <summary className="flex cursor-pointer items-center justify-between gap-3 px-4 py-3 text-sm">
              <span><span className="font-semibold">Version {r.revision}</span>
                <span className="text-muted-foreground"> · {r.author ?? ""} · {fmtDate(r.created_at)}{r.change_note ? ` · ${r.change_note}` : ""}</span></span>
              <ChevronDown className="text-muted-foreground size-4 shrink-0 transition-transform group-open:rotate-180" aria-hidden />
            </summary>
            <div className="space-y-2 border-t px-4 py-3 text-sm">
              <div className="font-medium">{r.title}</div>
              <p className="whitespace-pre-wrap">{r.description}</p>
              {r.expected_impact && <p className="text-muted-foreground">Impact: {r.expected_impact}</p>}
            </div>
          </details>
        ))}
      </CardContent>
    </Card>
  )
}

function ReviseCard({ detail, coach, onDone, onCancel }: { detail: IdeaDetail; coach: CoachSuggestion | null; onDone: (d: IdeaDetail) => void; onCancel: () => void }) {
  const i = detail.idea
  const [value, setValue] = useState<IdeaFields>({
    title: coach?.title ?? i.title, department: i.department, description: i.description,
    expected_impact: i.expected_impact,
    details: { ...Object.fromEntries(Object.entries(i.details ?? {}).filter(([k]) => !["maturity_stage", "pathway", "categories"].includes(k))),
      ...(coach ? { problem: coach.problem, solution: coach.solution } : {}) },
    visibility: i.visibility === "sensitive" ? "sensitive" : "normal",
    idea_type: i.idea_type ?? "",
    maturity_stage: i.maturity_stage ?? null, categories: i.categories ?? [], contributor_ids: [],
    confidentiality_ack: true, touches_customer_systems: false,
  })
  const prog = detail.innovation?.programme
  const programme = prog ? { name: prog.name, config: { categories: prog.categories, rules: prog.rules } } : null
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
        method: "PUT", body: JSON.stringify({ ...ideaPayload(value, { team: false }), change_note: note || null }),
      }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className={cn("border-brand/40 ring-brand/10 ring-4", (resubmit || coach) && "border-amber-300")}>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><PenLine className="size-5" /> {resubmit ? "Revise and resubmit" : coach ? "Accept AI suggestions" : "Edit before review"}</CardTitle>
        <CardDescription>Saves as version {i.revision + 1}. The AI re-assesses it.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {questions.length > 0 && (
          <Alert><AlertTitle>Questions worth answering</AlertTitle>
            <AlertDescription><ul className="list-disc pl-5">{questions.map((q) => <li key={q}>{q}</li>)}</ul></AlertDescription></Alert>
        )}
        <IdeaForm value={value} onChange={setValue} showSimilar={false} team={false} programme={programme} />
        <div className="space-y-2">
          <Label htmlFor="note">What changed? (optional)</Label>
          <Input id="note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Named the pilot team and added a baseline" />
        </div>
      </CardContent>
      <CardFooter className="justify-end gap-3">
        {error && <span className="text-destructive text-sm">{error}</span>}
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
        <Button onClick={save} disabled={!ideaValid(value, programme) || busy}>{busy ? "Saving…" : resubmit ? "Resubmit" : "Save new revision"}</Button>
      </CardFooter>
    </Card>
  )
}
