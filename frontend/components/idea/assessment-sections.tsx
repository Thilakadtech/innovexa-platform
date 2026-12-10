"use client"

/** Assessment engine v2 sections: idea understanding, strategic alignment, problem validation, coach comparison,
 *  run comparison and quality checks. Strategic fit and problem validation are shown side by side on purpose:
 *  an idea can fit the strategy while its problem is not yet shown to exist. */

import { useState } from "react"
import { CheckCircle2, ClipboardCheck, Eye, Flag, GitCompare, ShieldAlert, UserCheck } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import type { AlignmentClass, ClaimKind, Evaluation, IdeaDetail, IdeaUnderstanding, ProblemStatus, ProblemValidationView,
  StrategicAlignment, ValidationIssue, ValidationRecord } from "@/lib/types"
import { cn } from "@/lib/utils"

export const ALIGNMENT: Record<AlignmentClass, { label: string; tone: string }> = {
  strong: { label: "Strong alignment", tone: "border-emerald-300 bg-emerald-50 text-emerald-800" },
  moderate: { label: "Moderate alignment", tone: "border-sky-300 bg-sky-50 text-sky-800" },
  weak: { label: "Weak alignment", tone: "border-amber-300 bg-amber-50 text-amber-800" },
  none: { label: "No demonstrated alignment", tone: "border-slate-300 bg-slate-50 text-slate-700" },
  insufficient_context: { label: "Insufficient company context", tone: "border-slate-300 bg-slate-50 text-slate-700" },
}

export const PROBLEM: Record<ProblemStatus, { label: string; tone: string }> = {
  not_assessed: { label: "Not assessed", tone: "border-slate-300 bg-slate-50 text-slate-700" },
  not_validated: { label: "Not validated by company", tone: "border-amber-300 bg-amber-50 text-amber-800" },
  partially_validated: { label: "Partially validated", tone: "border-sky-300 bg-sky-50 text-sky-800" },
  validated: { label: "Validated", tone: "border-emerald-300 bg-emerald-50 text-emerald-800" },
  disputed: { label: "Validation disputed", tone: "border-rose-300 bg-rose-50 text-rose-800" },
  not_required: { label: "Validation not required", tone: "border-slate-300 bg-slate-50 text-slate-700" },
}

const CLAIM: Record<ClaimKind, { label: string; tone: string }> = {
  employee_claim: { label: "Employee claim", tone: "bg-slate-100 text-slate-700" },
  ai_inference: { label: "AI inference", tone: "bg-violet-50 text-violet-800" },
  supporting_evidence: { label: "Supporting evidence (unverified)", tone: "bg-sky-50 text-sky-800" },
  company_verified: { label: "Company-verified", tone: "bg-emerald-50 text-emerald-800" },
  contradictory_evidence: { label: "Contradicts the claim", tone: "bg-rose-50 text-rose-800" },
}

const CONNECTION: Record<string, string> = { direct: "Direct", indirect: "Indirect", weak: "Weak" }

function Heading({ icon: Icon, children, aside }: { icon: React.ElementType; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h4 className="flex items-center gap-1.5 text-sm font-semibold"><Icon className="text-primary size-4" /> {children}</h4>
      {aside}
    </div>
  )
}

function Bullets({ items, empty = "None noted" }: { items: string[]; empty?: string }) {
  if (!items?.length) return <p className="text-muted-foreground text-sm">{empty}</p>
  return <ul className="list-disc space-y-0.5 pl-5 text-sm">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
}

export function UnderstandingSection({ u }: { u: IdeaUnderstanding }) {
  const [all, setAll] = useState(false)
  const items = all ? u.key_elements : u.key_elements.slice(0, 6)
  return (
    <div className="space-y-2">
      <Heading icon={Eye}>What the AI understood</Heading>
      <p className="text-sm">{u.summary}</p>
      {u.key_elements.length > 0 && (
        <div>
          <div className="text-muted-foreground mb-1 text-[11px] font-semibold tracking-wide uppercase">Key elements of the proposal</div>
          <Bullets items={items} />
          {u.key_elements.length > 6 && (
            <button type="button" className="text-primary mt-1 text-xs hover:underline" onClick={() => setAll(!all)}>
              {all ? "Show fewer" : `Show all ${u.key_elements.length}`}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export function AlignmentSection({ sa, labels }: { sa: StrategicAlignment; labels: Record<string, string> }) {
  const c = ALIGNMENT[sa.classification] ?? ALIGNMENT.none
  return (
    <div className="space-y-2 rounded-lg border p-4">
      <Heading icon={Flag} aside={<Badge variant="outline" className={c.tone}>{c.label}</Badge>}>Strategic alignment</Heading>
      <p className="text-sm">{sa.explanation}</p>
      {sa.priorities.length > 0 && (
        <ul className="space-y-1.5 text-sm">
          {sa.priorities.map((p) => (
            <li key={p.priority_id}>
              <span className="font-medium">{labels[p.priority_id] ?? p.priority_id}</span>{" "}
              <Badge variant="outline" className="h-5 px-1.5 text-[10px]">{CONNECTION[p.connection] ?? p.connection}</Badge>{" "}
              <span className="text-muted-foreground">{p.rationale}</span>
            </li>
          ))}
        </ul>
      )}
      {sa.basis && <p className="text-muted-foreground text-[11px]">{sa.basis}</p>}
    </div>
  )
}

export function ProblemSection({ pv, records, canValidate, ideaId, onChanged }: {
  pv: ProblemValidationView; records: ValidationRecord[]; canValidate: boolean; ideaId: string; onChanged: () => void
}) {
  // The live status comes from people's records, which can be newer than this assessment.
  const latest = records.length ? records[records.length - 1] : null
  const status: ProblemStatus = latest?.status ?? pv.status ?? "not_validated"
  const s = PROBLEM[status] ?? PROBLEM.not_validated
  return (
    <div className="space-y-3 rounded-lg border p-4">
      <Heading icon={ClipboardCheck} aside={<Badge variant="outline" className={s.tone}>{s.label}</Badge>}>Problem validation</Heading>
      <dl className="grid gap-x-3 gap-y-1.5 text-sm sm:grid-cols-[130px_1fr]">
        <dt className="text-muted-foreground">Problem</dt><dd>{pv.problem}</dd>
        <dt className="text-muted-foreground">Who has it</dt><dd>{pv.who_experiences}</dd>
        <dt className="text-muted-foreground">Frequency</dt><dd>{pv.frequency}</dd>
        <dt className="text-muted-foreground">Current impact</dt><dd>{pv.current_impact}</dd>
      </dl>
      {pv.evidence.length > 0 && (
        <div>
          <div className="text-muted-foreground mb-1 text-[11px] font-semibold tracking-wide uppercase">Evidence available</div>
          <ul className="space-y-1">
            {pv.evidence.map((e, i) => (
              <li key={i} className="text-sm">
                <span className={cn("mr-1.5 rounded px-1.5 py-0.5 text-[10px] font-medium", CLAIM[e.kind]?.tone)}>{CLAIM[e.kind]?.label ?? e.kind}</span>
                {e.statement}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div>
        <div className="text-muted-foreground mb-1 text-[11px] font-semibold tracking-wide uppercase">Evidence missing</div>
        <Bullets items={pv.missing_evidence} />
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <div>
          <div className="text-muted-foreground mb-1 text-[11px] font-semibold tracking-wide uppercase">Suggested validator (advisory)</div>
          <ul className="space-y-0.5 text-sm">{pv.suggested_validators.map((v) => (
            <li key={v.who}><span className="font-medium">{v.who}</span> <span className="text-muted-foreground">{v.why}</span></li>
          ))}</ul>
        </div>
        <div>
          <div className="text-muted-foreground mb-1 text-[11px] font-semibold tracking-wide uppercase">Recommended next steps</div>
          <Bullets items={pv.next_steps} />
        </div>
      </div>
      <p className="bg-muted/50 rounded-md px-3 py-2 text-sm">{pv.conclusion}</p>
      {records.length > 0 && (
        <div className="space-y-1">
          <div className="text-muted-foreground text-[11px] font-semibold tracking-wide uppercase">Validation by people</div>
          {records.map((r) => (
            <div key={r.id} className="flex gap-2 text-sm">
              <UserCheck className="text-success mt-0.5 size-4 shrink-0" />
              <span><span className="font-medium">{PROBLEM[r.status]?.label}</span> · {r.actor_name} ({r.source.replace("_", " ")}), {fmtDate(r.created_at)}: <span className="text-muted-foreground">{r.note}</span></span>
            </div>
          ))}
          {latest && latest.status !== pv.status && <p className="text-muted-foreground text-[11px]">Recorded after this assessment ran. A new assessment including it starts automatically; refresh in a moment.</p>}
        </div>
      )}
      {canValidate && <RecordValidation ideaId={ideaId} onDone={onChanged} />}
    </div>
  )
}

export function RecordValidation({ ideaId, endpoint, onDone, subject = "idea" }: { ideaId: string; endpoint?: string; onDone: () => void; subject?: "idea" | "problem" }) {
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState("partially_validated")
  const [source, setSource] = useState("hr")
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const save = async () => {
    setBusy(true); setError("")
    try {
      await apiFetch(endpoint ?? `/api/ideas/${ideaId}/validation`, { method: "POST", body: JSON.stringify({ status, source, note }) })
      setOpen(false); setNote(""); onDone()
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button size="sm" variant="outline"><CheckCircle2 /> Record validation</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Record problem validation</DialogTitle>
          <DialogDescription>{subject === "problem" ? "Say what you checked and what you found. Ideas linked to this problem are re-assessed with it. It is evidence about the problem, not an approval of any idea." : "Say what you checked and what you found. This is evidence about the problem, not an approval or rejection of the idea."}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5"><Label>Finding</Label>
              <Select value={status} onValueChange={setStatus}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{(["not_validated", "partially_validated", "validated", "disputed", "not_required"] as ProblemStatus[]).map((k) => (
                  <SelectItem key={k} value={k}>{PROBLEM[k].label}</SelectItem>))}</SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5"><Label>Source</Label>
              <Select value={source} onValueChange={setSource}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{["hr", "department_head", "finance", "security", "engineering", "customer", "process_owner", "pilot", "measurement", "other"].map((k) => (
                  <SelectItem key={k} value={k}>{k.replace("_", " ").replace(/^./, (c) => c.toUpperCase())}</SelectItem>))}</SelectContent>
              </Select>
            </div>
          </div>
          <div className="space-y-1.5"><Label htmlFor="vnote">What was checked and found</Label>
            <Textarea id="vnote" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. HR pulse survey: 18 of 60 respondents mention difficulty planning their week" />
          </div>
          {error && <p className="text-destructive text-sm">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button onClick={save} disabled={busy || note.trim().length < 10}>{busy ? "Saving…" : "Save"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function CoachComparison({ original, imp }: {
  original: { title: string; problem: string; solution: string }
  imp: NonNullable<Evaluation["report"]>["improvements"]
}) {
  const rows: [string, string, string][] = [
    ["Title", original.title, imp.suggested_title],
    ["Problem", original.problem, imp.suggested_problem],
    ["Solution", original.solution, imp.suggested_solution],
  ]
  return (
    <div className="space-y-3">
      <div className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-[90px_1fr_1fr]">
        <div className="hidden sm:block" />
        <div className="text-muted-foreground hidden text-[11px] font-semibold tracking-wide uppercase sm:block">Your original</div>
        <div className="text-muted-foreground hidden text-[11px] font-semibold tracking-wide uppercase sm:block">Suggested wording</div>
        {rows.map(([k, a, b]) => (
          <div key={k} className="contents">
            <div className="text-muted-foreground">{k}</div>
            <div className="text-foreground/80">{a || <span className="text-muted-foreground italic">Not provided</span>}</div>
            <div className={cn(a.trim() !== b.trim() && "font-medium")}>{b}</div>
          </div>
        ))}
      </div>
      {(imp.what_changed || imp.why) && (
        <p className="text-sm"><span className="font-medium">What changes: </span>{imp.what_changed} {imp.why && <span className="text-muted-foreground">Why: {imp.why}</span>}</p>
      )}
      {imp.changes_scope && <Badge variant="outline" className="border-amber-300 bg-amber-50 text-amber-800">Changes scope, users or objective</Badge>}
      {imp.alternatives && imp.alternatives.length > 0 && (
        <div className="space-y-1">
          <div className="text-muted-foreground text-[11px] font-semibold tracking-wide uppercase">Alternatives to consider (not your proposal)</div>
          <ul className="space-y-1 text-sm">{imp.alternatives.map((a) => (
            <li key={a.title}><span className="font-medium">{a.title}.</span> {a.description} <span className="text-muted-foreground">{a.why}</span>
              {(a.changes_scope || a.changes_users || a.changes_objectives) && (
                <span className="text-muted-foreground"> · changes {[a.changes_scope && "scope", a.changes_users && "users", a.changes_objectives && "objectives"].filter(Boolean).join(", ")}</span>)}
            </li>))}</ul>
        </div>
      )}
    </div>
  )
}

export function QualityChecks({ issues }: { issues: ValidationIssue[] }) {
  if (!issues?.length) return null
  return (
    <details className="rounded-lg border">
      <summary className="hover:bg-muted/50 flex cursor-pointer list-none items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-medium">
        <ShieldAlert className="size-3.5 text-amber-600" /> Quality checks on this assessment ({issues.length})
      </summary>
      <ul className="space-y-1 border-t px-4 py-2 text-xs">
        {issues.map((i, n) => <li key={n} className={i.level === "error" ? "text-destructive" : "text-muted-foreground"}>{i.message}</li>)}
      </ul>
    </details>
  )
}

export function CompareRuns({ ideaId, a, b }: { ideaId: string; a: number; b: number }) {
  const [reasons, setReasons] = useState<string[] | null>(null)
  const [busy, setBusy] = useState(false)
  const load = async () => {
    setBusy(true)
    try {
      const r = await apiFetch<{ reasons: string[] }>(`/api/ideas/${ideaId}/evaluations/compare?a=${a}&b=${b}`)
      setReasons(r.reasons)
    } finally { setBusy(false) }
  }
  return reasons ? (
    <div className="bg-muted/40 rounded-md px-3 py-2 text-xs">
      <div className="mb-1 font-semibold">Why this run differs from the latest</div>
      <ul className="list-disc space-y-0.5 pl-4">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>
    </div>
  ) : (
    <Button size="sm" variant="ghost" onClick={load} disabled={busy}><GitCompare /> Why does this run differ from the latest?</Button>
  )
}

export function canValidateProblem(d: IdeaDetail, roles: string[]): boolean {
  return !d.is_submitter && (roles.some((r) => ["REV", "SME", "DEP", "LDR"].includes(r)) || !!d.is_manager)
}

