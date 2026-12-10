"use client"

import { useEffect, useState } from "react"
import { AlertTriangle, Bot, Briefcase, Building2, CheckCircle2, Flag, HelpCircle, Lightbulb, Loader2, RefreshCw, Sparkles, Target } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Separator } from "@/components/ui/separator"
import { apiFetch } from "@/lib/api"
import { CATEGORY_LABELS, CONFIDENCE_HELP, CONFIDENCE_STYLES, CRITERION_LABELS, CRITERION_WEIGHTS, IDEA_TYPE_LABELS, PRIORITY_LABELS, fmtDate, ideaTypeStyle, providerLabel, ratingTone, registerProviderLabels, scoreTone } from "@/lib/format"
import type { Evidence, Evaluation, Meta, ValidationRecord } from "@/lib/types"
import { AlignmentSection, CoachComparison, CompareRuns, ProblemSection, QualityChecks, UnderstandingSection } from "./assessment-sections"
import { cn } from "@/lib/utils"

function List({ items, empty = "None noted" }: { items: string[]; empty?: string }) {
  if (!items.length) return <p className="text-muted-foreground text-sm">{empty}</p>
  return <ul className="list-disc space-y-1 pl-5 text-sm">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
}

function Section({ icon: Icon, title, children }: { icon: React.ElementType; title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <h4 className="flex items-center gap-1.5 text-sm font-semibold"><Icon className="text-primary size-4" /> {title}</h4>
      {children}
    </div>
  )
}

export interface CoachSuggestion { title: string; problem: string; solution: string }

export function AIReportCard({ evaluation, evaluations, ideaId, canRerun, canAccept, onAccept, onChanged, evidence = {},
  evidenceByEval = {}, validations = [], canValidate = false, original }: {
  evidence?: Record<string, Evidence>
  evidenceByEval?: Record<string, Record<string, Evidence>>
  validations?: ValidationRecord[]
  canValidate?: boolean
  original?: { title: string; problem: string; solution: string }
  evaluation: Evaluation | null
  evaluations: Evaluation[]
  ideaId: string
  canRerun: boolean
  canAccept: boolean
  onAccept: (s: CoachSuggestion) => void
  onChanged: () => void
}) {
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [labels, setLabels] = useState<Record<string, string>>(PRIORITY_LABELS)
  useEffect(() => {
    apiFetch<Meta>("/api/meta").then((m) => { registerProviderLabels(m.ai?.providers); setLabels({ ...PRIORITY_LABELS,
      ...Object.fromEntries((m.strategic_priorities ?? []).map((p) => [p.id, p.label])) }) }).catch(() => {})
  }, [])
  const [rubrics, setRubrics] = useState<Record<string, Record<string, { label: string; weight: number; anchors?: string[] }>>>({})
  useEffect(() => {
    type V = { version: string; criteria: { key: string; label: string; weight: number; anchors?: string[] }[] }
    apiFetch<{ versions: V[]; programme_versions?: V[] }>("/api/rubric")
      .then((r) => setRubrics(Object.fromEntries([...r.versions, ...(r.programme_versions ?? [])].map((v) => [v.version, Object.fromEntries(v.criteria.map((c) => [c.key, c]))]))))
      .catch(() => {})
  }, [])
  const ev = evaluations.find((e) => e.id === selectedId) ?? evaluation
  const rubric = (ev?.rubric_version && rubrics[ev.rubric_version]) || {}
  const evid = (ev && evidenceByEval[String(ev.id)]) || evidence
  const rep = ev?.report
  const imp = rep?.improvements

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Bot className="text-primary size-5" /> AI assessment</CardTitle>
        <CardDescription>
          Advice only: strategic fit does not prove a problem exists, and missing evidence does not make an idea bad. People decide.{" "}
          {ev && ev.status === "done" && <span title={`Assessment #${ev.id} · ${ev.rubric_version} · ${ev.prompt_version}${ev.profile_version ? ` · company profile v${ev.profile_version}` : ""}`}>{providerLabel(ev.provider, ev.model)} · v{ev.revision} · {fmtDate(ev.completed_at ?? ev.created_at)}</span>}
        </CardDescription>
        {canRerun && <CardAction><RerunControl ideaId={ideaId} onDone={() => { setSelectedId(null); onChanged() }} /></CardAction>}
      </CardHeader>
      <CardContent className="space-y-6">
        {!ev && <p className="text-muted-foreground text-sm">No AI assessment yet. Use “Re-evaluate” to run one.</p>}
        {ev?.status === "pending" && (
          <div className="text-muted-foreground flex items-center gap-2 text-sm"><Loader2 className="size-4 animate-spin" /> Evaluating with {providerLabel(ev.requested_provider, null)}…</div>
        )}
        {ev?.status === "failed" && (
          <Alert variant="destructive"><AlertTitle>AI unavailable</AlertTitle>
            <AlertDescription>{ev.error} The idea is saved. Retry with “Re-evaluate” or continue with manual review.</AlertDescription></Alert>
        )}
        {ev?.status === "done" && (ev.error || ev.fallback) && (
          <Alert className="border-amber-200 bg-amber-50"><AlertTriangle /><AlertTitle>Offline fallback: not a live AI result</AlertTitle><AlertDescription>{ev.error}</AlertDescription></Alert>
        )}
        {ev?.status === "done" && ev.provider === "offline" && !ev.error && (
          <p className="text-muted-foreground text-xs">Offline rubric (no AI model configured).</p>
        )}
        {rep && ev && imp && (
          <>
            <div className="flex flex-wrap items-center gap-6">
              <div className="min-w-28 text-center">
                {ev.complete ? (
                  <>
                    <div className={cn("text-4xl font-bold tabular-nums", scoreTone(ev.weighted_score))}>{ev.weighted_score?.toFixed(1)}</div>
                    <div className="text-muted-foreground text-xs">rubric score / 100</div>
                  </>
                ) : (
                  <>
                    <div className="text-lg font-semibold text-amber-700">Incomplete assessment</div>
                    <div className="text-muted-foreground text-xs">
                      {ev.missing_criteria?.length ? `Unknown: ${ev.missing_criteria.map((k) => rubric[k]?.label ?? CRITERION_LABELS[k] ?? k).join(", ")}` : "some criteria are Unknown"}
                    </div>
                  </>
                )}
              </div>
              <div className="min-w-60 flex-1 space-y-2">
                <div className="flex flex-wrap gap-2">
                  {rep.idea_type && <Badge variant="outline" className={ideaTypeStyle(rep.idea_type)}>{IDEA_TYPE_LABELS[rep.idea_type] ?? rep.idea_type}</Badge>}
                  <Badge variant="secondary">{CATEGORY_LABELS[rep.category] ?? rep.category}</Badge>
                  <Badge variant="outline" className={rep.clarity === "vague" ? "border-amber-300 text-amber-800" : ""}>
                    {rep.clarity === "vague" ? "Needs clarification" : rep.clarity === "clear" ? "Clearly described" : "Partly clear"}
                  </Badge>
                  <Badge variant="outline" className={CONFIDENCE_STYLES[rep.confidence]}>{rep.confidence} confidence</Badge>
                </div>
                <p className="text-sm">{rep.summary}</p>
              </div>
            </div>

            {rep.idea_understanding && <UnderstandingSection u={rep.idea_understanding} />}

            {(rep.strategic_alignment || rep.problem_validation) && (
              <div className="space-y-4">
                {rep.strategic_alignment && <AlignmentSection sa={rep.strategic_alignment} labels={labels} />}
                {rep.problem_validation && (
                  <ProblemSection pv={rep.problem_validation} records={validations} canValidate={canValidate} ideaId={ideaId} onChanged={onChanged} />
                )}
              </div>
            )}

            <div className="space-y-3">
              {rep.criteria.map((c) => (
                <div key={c.key} className="grid gap-1 sm:grid-cols-[170px_1fr]">
                  <div className="flex items-center justify-between gap-2 text-sm sm:block">
                    <div className="font-medium">{rubric[c.key]?.label ?? CRITERION_LABELS[c.key] ?? c.key}</div>
                    <div className="text-muted-foreground text-xs">weight {rubric[c.key]?.weight ?? CRITERION_WEIGHTS[c.key] ?? "?"}%</div>
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <div className="flex gap-1" aria-label={c.rating == null ? "Unknown" : `${c.rating} of 5`}>
                        {[1, 2, 3, 4, 5].map((n) => (
                          <span key={n} className={cn("h-2.5 w-7 rounded-sm", c.rating != null && n <= c.rating ? ratingTone(c.rating) : "bg-muted")} />
                        ))}
                      </div>
                      <span className="w-16 text-sm font-semibold tabular-nums">{c.rating == null ? "Unknown" : `${c.rating} / 5`}</span>
                      <Badge variant="outline" className="text-muted-foreground h-5 cursor-help border-dashed px-1.5 text-[10px] font-normal"
                        title={CONFIDENCE_HELP[c.confidence]} aria-label={`Evidence confidence ${c.confidence}: ${CONFIDENCE_HELP[c.confidence]}`}>
                        Evidence: {c.confidence}
                      </Badge>
                    </div>
                    <Justification c={c} evidence={evid} anchors={rubric[c.key]?.anchors} refLabel={(r) => refTitle(r, labels)} />
                  </div>
                </div>
              ))}
              <p className="text-muted-foreground text-[11px]">Weighted score out of 100, shown only when every criterion is rated. Unknown means missing evidence, not a low rating.
                {" "}The bars are the rating (how favourable). &quot;Evidence: low / medium / high&quot; is separate: how well the rating is backed by evidence. A 3/5 can have low evidence (based only on the employee&apos;s description) and a 4/5 can have high evidence (directly supported by the company profile).</p>
            </div>

            {rep.business_case && (
              <div className="space-y-3 rounded-lg border border-green-200 bg-green-50/40 p-4">
                <h4 className="flex items-center gap-1.5 text-sm font-semibold"><Briefcase className="size-4 text-success" /> Business case (AI draft, unverified)</h4>
                <dl className="grid gap-2 text-sm sm:grid-cols-[170px_1fr]">
                  <dt className="text-muted-foreground">Target customer</dt><dd>{rep.business_case.target_customer}</dd>
                  <dt className="text-muted-foreground">Market opportunity</dt><dd>{rep.business_case.market_opportunity}</dd>
                  <dt className="text-muted-foreground">Revenue potential</dt><dd>{rep.business_case.revenue_potential}</dd>
                  <dt className="text-muted-foreground">Client impact</dt><dd>{rep.business_case.client_impact}</dd>
                  <dt className="text-muted-foreground">Fit with the company</dt><dd>{rep.business_case.company_fit}</dd>
                </dl>
                <div className="grid gap-4 md:grid-cols-2">
                  <div><div className="mb-1 text-xs font-semibold">Assumptions to test</div><List items={rep.business_case.key_assumptions} /></div>
                  <div><div className="mb-1 text-xs font-semibold">Cheap ways to validate</div><List items={rep.business_case.validation_steps} /></div>
                </div>
              </div>
            )}

            <div className="grid gap-6 md:grid-cols-2">
              {!rep.strategic_alignment && <Section icon={Flag} title="Strategic priorities">
                {rep.strategic_priorities.length ? (
                  <ul className="space-y-1 text-sm">{rep.strategic_priorities.map((p) => (
                    <li key={p.priority_id}><span className="font-medium">{labels[p.priority_id] ?? p.priority_id}</span> <span className="text-muted-foreground">{p.rationale}</span></li>
                  ))}</ul>
                ) : <p className="text-muted-foreground text-sm">No configured priority matched.</p>}
              </Section>}
              <Section icon={Building2} title="Suggested departments (a reviewer confirms)">
                <ul className="space-y-1 text-sm">{rep.suggested_departments.map((d) => (
                  <li key={d.department}><span className="font-medium">{d.department}</span>: <span className="text-muted-foreground">{d.reason} Check: {d.responsibility}.</span></li>
                ))}</ul>
              </Section>
            </div>

            <Separator />

            <div className="space-y-3 rounded-lg border border-blue-200 bg-blue-50/40 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="flex items-center gap-1.5 text-sm font-semibold"><Sparkles className="text-primary size-4" /> AI coach suggestions</h4>
                {canAccept && (
                  <Button size="sm" onClick={() => onAccept({ title: imp.suggested_title, problem: imp.suggested_problem, solution: imp.suggested_solution })}>
                    Review &amp; accept into a new revision
                  </Button>
                )}
              </div>
              {original ? <CoachComparison original={original} imp={imp} /> : (
                <dl className="grid gap-2 text-sm sm:grid-cols-[110px_1fr]">
                  <dt className="text-muted-foreground">Title</dt><dd>{imp.suggested_title}</dd>
                  <dt className="text-muted-foreground">Problem</dt><dd>{imp.suggested_problem}</dd>
                  <dt className="text-muted-foreground">Solution</dt><dd>{imp.suggested_solution}</dd>
                </dl>
              )}
              <p className="text-sm"><span className="text-muted-foreground">Smallest pilot: </span>{imp.mvp_scope}</p>
              <p className="text-muted-foreground text-[11px]">Nothing changes unless you accept. Accepting opens an editable new version, keeps your original and earlier assessments, and runs a new assessment.</p>
            </div>

            <details className="group rounded-lg border">
            <summary className="hover:bg-muted/50 flex cursor-pointer list-none items-center justify-between rounded-lg px-4 py-3 text-sm font-semibold">
              Measures, risks and assumptions <span className="text-muted-foreground text-xs font-normal group-open:hidden">Show</span><span className="text-muted-foreground hidden text-xs font-normal group-open:inline">Hide</span>
            </summary>
            <div className="grid gap-6 border-t p-4 md:grid-cols-2">
              <Section icon={Target} title="Success measures"><List items={imp.success_metrics} /></Section>
              {imp.clarifying_questions.length > 0 && (
                <Section icon={HelpCircle} title="Questions for the contributor"><List items={imp.clarifying_questions} /></Section>
              )}
              <Section icon={HelpCircle} title="Missing information"><List items={rep.missing_information} /></Section>
              <Section icon={AlertTriangle} title="Risks & mitigations">
                <ul className="space-y-2 text-sm">
                  {rep.risks.map((r, i) => <li key={i}><span className="font-medium">{r.risk}.</span> <span className="text-muted-foreground">{r.mitigation}</span></li>)}
                </ul>
              </Section>
              <Section icon={CheckCircle2} title="Likely benefits"><List items={rep.benefits} /></Section>
              <Section icon={HelpCircle} title="Assumptions (unverified)"><List items={rep.assumptions} /></Section>
              {imp.edge_cases.length > 0 && <Section icon={AlertTriangle} title="Edge cases"><List items={imp.edge_cases} /></Section>}
              <Section icon={Lightbulb} title="Uncertainty"><p className="text-sm">{rep.uncertainty}</p></Section>
            </div>
            </details>

            <div className="bg-accent/60 rounded-lg p-4 text-sm">
              <span className="font-semibold">Suggested next step: </span>{rep.recommended_next_step}
            </div>
            <QualityChecks issues={ev.validation_issues ?? []} />
          </>
        )}
        {evaluations.length > 1 && (
          <div className="space-y-2">
            <Label className="text-muted-foreground text-xs">Assessment runs (compare models or revisions)</Label>
            <div className="flex flex-wrap gap-2">
              {evaluations.map((e) => (
                <Button key={e.id} size="sm" variant={e.id === ev?.id ? "secondary" : "outline"} onClick={() => setSelectedId(e.id)}>
                  r{e.revision} · {providerLabel(e.provider ?? e.requested_provider, e.model)}{e.fallback ? " (fallback)" : ""} · {e.status !== "done" ? e.status : e.complete ? e.weighted_score?.toFixed(1) : "incomplete"}
                </Button>
              ))}
            </div>
            {ev && evaluation && ev.id !== evaluation.id && ev.status === "done" && evaluation.status === "done" && (
              <CompareRuns key={ev.id} ideaId={ideaId} a={ev.id} b={evaluation.id} />
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function refTitle(r: string, labels: Record<string, string>) {
  if (r.startsWith("PROFILE-")) {
    const part = r.split(".")[1]
    return part === "company" ? `Company profile ${r.split(".")[0].replace("PROFILE-", "")}` : labels[part] ?? r
  }
  return `Field "${r.split(".").slice(1).join(".")}" of ${r.split(".")[0]}`
}

function RerunControl({ ideaId, onDone }: { ideaId: string; onDone: () => void }) {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [open, setOpen] = useState(false)
  const [provider, setProvider] = useState("default")
  const [model, setModel] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  useEffect(() => { if (open && !meta) apiFetch<Meta>("/api/meta").then(setMeta).catch(() => {}) }, [open, meta])
  const p = meta?.ai.providers.find((x) => x.name === provider)

  const run = async () => {
    setBusy(true)
    setError("")
    try {
      await apiFetch(`/api/ideas/${ideaId}/evaluate`, {
        method: "POST",
        body: JSON.stringify(provider === "default" ? {} : { provider, model: model || null }),
      })
      setOpen(false)
      onDone()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button size="sm" variant="outline"><RefreshCw /> Re-evaluate</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Run a new AI evaluation</DialogTitle>
          <DialogDescription>Pick any configured provider and model. Earlier runs are kept so you can compare.</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label>AI provider</Label>
            <Select value={provider} onValueChange={(v) => { setProvider(v); setModel("") }}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="default">Default ({meta ? (meta.ai.providers.find((x) => x.name === meta.ai.resolved_provider)?.label ?? meta.ai.resolved_provider) : "…"})</SelectItem>
                {meta?.ai.providers.map((x) => (
                  <SelectItem key={x.name} value={x.name} disabled={!x.configured}>
                    {x.label}{!x.configured && ` (set ${x.key_env})`}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {p && p.name !== "offline" && (
            <div className="space-y-1.5">
              <Label htmlFor="model">Model</Label>
              <Input id="model" list="model-options" value={model} onChange={(e) => setModel(e.target.value)} placeholder={p.default_model || "model id"} />
              <datalist id="model-options">{p.suggested_models.map((m) => <option key={m} value={m} />)}</datalist>
            </div>
          )}
          {error && <p className="text-destructive text-sm">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button onClick={run} disabled={busy}>{busy ? "Starting…" : "Run evaluation"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}


const EVIDENCE_TONE: Record<Evidence["kind"], string> = {
  priority: "border-l-[#FF621A] bg-[#FFF3EC]",
  company: "border-l-navy bg-muted/60",
  idea: "border-l-[#0B5F57] bg-[#E6F8F6]/60",
  document: "border-l-[#0B5F57] bg-[#E6F8F6]/60",
  company_evidence: "border-l-sky-600 bg-sky-50",
  validation: "border-l-emerald-600 bg-emerald-50",
}

/** Why a criterion got its rating: the reasoning, what it was judged against (resolved company-profile items and
 *  the idea's own words), and the rating guide for the criterion. */
function Justification({ c, evidence, anchors, refLabel }: {
  c: Evaluation["report"] extends infer R ? R extends { criteria: (infer C)[] } ? C : never : never
  evidence: Record<string, Evidence>; anchors?: string[]; refLabel: (r: string) => string
}) {
  const items = c.references.map((r: string) => ({ r, e: evidence[r] }))
  const order: Record<Evidence["kind"], number> = { validation: 0, company_evidence: 1, priority: 2, company: 3, idea: 4, document: 5 }
  items.sort((a: { e?: Evidence }, b: { e?: Evidence }) => (a.e ? order[a.e.kind] : 3) - (b.e ? order[b.e.kind] : 3))
  return (
    <div className="mt-1.5 space-y-1.5">
      <p className="text-foreground/80 text-[13px] leading-relaxed"><span className="font-medium">Why: </span>{c.rationale}</p>
      {items.length > 0 && (
        <div className="space-y-1">
          <div className="text-muted-foreground text-[11px] font-semibold tracking-wide uppercase">Judged against</div>
          <ul className="space-y-1">
            {items.map(({ r, e }: { r: string; e?: Evidence }) => (
              <li key={r} className={cn("rounded-md border-l-2 px-2.5 py-1.5 text-xs", e ? EVIDENCE_TONE[e.kind] : "border-l-muted bg-muted/40")} title={r}>
                <span className="font-medium">{e?.label ?? refLabel(r)}</span>
                {e?.status && <span className="text-muted-foreground"> ({e.status})</span>}
                {e?.quote && <span className="text-muted-foreground"> · &ldquo;{e.quote}&rdquo;</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {(c.missing_evidence?.length ?? 0) > 0 && (
        <p className="text-muted-foreground text-[12px]"><span className="font-medium">Missing: </span>{c.missing_evidence!.join("; ")}</p>
      )}
      {(c.assumptions?.length ?? 0) > 0 && (
        <p className="text-muted-foreground text-[12px]"><span className="font-medium">Assumes: </span>{c.assumptions!.join("; ")}</p>
      )}
      {anchors && anchors.length >= 3 && (
        <p className="text-muted-foreground text-[11px]">Rating guide: 1 = {anchors[0]} · 3 = {anchors[1]} · 5 = {anchors[2]}</p>
      )}
    </div>
  )
}
