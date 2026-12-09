"use client"

import { useEffect, useMemo, useState } from "react"
import {
  AlertTriangle, BadgeCheck, CalendarClock, Check, Copy, Gavel, Gift, Layers, ListChecks, Rocket, ShieldCheck, Sparkles, Trophy,
  UserPlus, Users, X,
} from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import { OUTCOME_LABELS, STAGES, fmtDay, inrOrUndisclosed, type InnovationView, type Reward } from "@/lib/innovation"
import type { IdeaDetail, User } from "@/lib/types"
import { cn } from "@/lib/utils"

type Prog = NonNullable<InnovationView["programme"]>

/** Maturity, pathway, categories and team: shown on every idea that has them. */
export function MaturityCard({ detail, onChanged }: { detail: IdeaDetail; onChanged: () => void }) {
  const inv = detail.innovation
  const [people, setPeople] = useState<User[]>([])
  const [adding, setAdding] = useState("")
  const [error, setError] = useState("")
  useEffect(() => { if (inv?.can_edit_team) apiFetch<User[]>("/api/users").then(setPeople).catch(() => {}) }, [inv?.can_edit_team])
  if (!inv) return null
  const cats = inv.programme?.categories ?? []
  const add = async (user_id: string) => {
    setError("")
    try { await apiFetch(`/api/ideas/${detail.idea.id}/contributors`, { method: "POST", body: JSON.stringify({ user_id }) }); setAdding(""); onChanged() }
    catch (e) { setError((e as Error).message) }
  }
  const remove = async (id: number) => {
    setError("")
    try { await apiFetch(`/api/ideas/${detail.idea.id}/contributors/${id}`, { method: "DELETE" }); onChanged() }
    catch (e) { setError((e as Error).message) }
  }
  const onTeam = new Set(inv.contributors.map((c) => c.user_id))
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5 sm:px-6">
        <CardTitle className="flex flex-wrap items-center gap-2 text-base"><Layers className="size-4" /> Innovation maturity
          {inv.pathway && <Badge variant="outline" className={inv.pathway === "fast_track" ? "border-teal text-teal" : ""}>{inv.pathway === "fast_track" ? "Fast track: existing work" : "New idea journey"}</Badge>}
        </CardTitle>
        <CardDescription>{inv.maturity_stage ? `Stage ${inv.maturity_stage}: ${inv.stage_label} (as stated by the employee; reaching a stage does not prove impact).` : "Maturity stage not stated (submitted before stages existed)."}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 px-5 sm:px-6">
        <ol className="grid grid-cols-7 gap-1" aria-label="Maturity stages">
          {STAGES.map((s) => {
            const done = (inv.maturity_stage ?? 0) >= s.stage
            const here = inv.maturity_stage === s.stage
            return (
              <li key={s.stage} className="min-w-0 text-center" aria-current={here ? "step" : undefined}>
                <div className={cn("h-1.5 rounded-full", done ? "bg-teal" : "bg-muted")} />
                <div className={cn("mt-1.5 truncate text-[11px] leading-tight", here ? "text-navy font-semibold" : "text-muted-foreground")} title={s.label}>{s.label}</div>
              </li>
            )
          })}
        </ol>
        {inv.categories.length > 0 && (
          <div className="flex flex-wrap gap-1.5">{inv.categories.map((k) => <Badge key={k} variant="secondary">{cats.find((c) => c.key === k)?.label ?? k}</Badge>)}</div>
        )}
        <div>
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold"><Users className="size-4" /> Team</div>
          <ul className="flex flex-wrap gap-2">
            {inv.contributors.map((c) => (
              <li key={c.id} className="bg-muted inline-flex items-center gap-1 rounded-full py-1 pr-1 pl-3 text-sm">
                {c.name}{c.role === "lead" && <span className="text-muted-foreground text-xs"> · lead</span>}
                {inv.can_edit_team && c.role !== "lead" ? (
                  <button type="button" aria-label={`Remove ${c.name}`} onClick={() => remove(c.id)} className="hover:bg-background rounded-full p-0.5"><X className="size-3.5" /></button>
                ) : <span className="w-1" />}
              </li>
            ))}
            {inv.can_edit_team && (
              <li>
                <Select value={adding} onValueChange={(v) => { setAdding(v); add(v) }}>
                  <SelectTrigger className="h-8 w-auto gap-1 text-sm"><UserPlus className="size-4" /><SelectValue placeholder="Add a colleague" /></SelectTrigger>
                  <SelectContent>{people.filter((p) => !onTeam.has(p.id) && (p.roles ?? []).some((r) => r !== "ADM" && r !== "PLT")).map((p) => (
                    <SelectItem key={p.id} value={p.id}>{p.name} · {p.department}</SelectItem>
                  ))}</SelectContent>
                </Select>
              </li>
            )}
          </ul>
          {error && <p className="text-destructive mt-2 text-sm">{error}</p>}
        </div>
      </CardContent>
    </Card>
  )
}

function SlaLine({ p }: { p: Prog }) {
  const s = p.sla
  if (!s) return null
  return (
    <div className={cn("flex flex-wrap items-center gap-2 rounded-xl border px-3 py-2 text-sm", s.overdue && "border-red-200 bg-red-50")}>
      <CalendarClock className="size-4" aria-hidden />
      {s.decided_on ? <span>First panel decision {fmtDay(s.decided_on)} ({s.met ? "within" : "after"} the {s.working_days}-working-day target, due {fmtDay(s.due_on)})</span>
        : s.overdue ? <span className="font-medium text-red-700">Panel decision overdue: was due {fmtDay(s.due_on)} ({s.working_days} working days)</span>
          : <span>Panel decision due by {fmtDay(s.due_on)} ({s.working_days} working days{s.days_left != null ? `, ${s.days_left} day(s) left` : ""})</span>}
      {!s.confirmed && <Badge variant="outline" className="border-amber-300 text-amber-800" title={s.note}>SLA not yet confirmed</Badge>}
    </div>
  )
}

function CheckRow({ icon: Icon, label, rec, empty }: { icon: React.ElementType; label: string; rec?: { status?: string; note?: string; by?: string; at?: string; reference?: string; earliest_id?: string }; empty: string }) {
  const text: Record<string, string> = {
    clear: "Not in the backlog or existing plans", in_backlog: "Already planned or in the backlog", none: "No earlier duplicate",
    earliest: "Earliest submission (keeps its place)", later_duplicate: `Duplicate of ${rec?.earliest_id ?? "an earlier idea"}, which was first`,
    pending: "Customer approval needed, not yet obtained", approved: "Customer approval recorded", declined: "Customer declined",
    not_needed: "No customer system involved",
  }
  const bad = ["in_backlog", "later_duplicate", "pending", "declined"].includes(rec?.status ?? "")
  return (
    <li className="flex gap-3 text-sm">
      <Icon className={cn("mt-0.5 size-4 shrink-0", !rec?.status ? "text-muted-foreground" : bad ? "text-amber-600" : "text-teal")} aria-hidden />
      <div className="min-w-0">
        <div><span className="font-medium">{label}:</span> {rec?.status ? text[rec.status] ?? rec.status : <span className="text-muted-foreground">{empty}</span>}
          {rec?.reference && <span className="text-muted-foreground"> ({rec.reference})</span>}</div>
        {rec?.note && <div className="text-muted-foreground text-xs">{rec.note} · {rec.by}{rec.at ? `, ${fmtDate(rec.at)}` : ""}</div>}
      </div>
    </li>
  )
}

/** The programme layer: SLA, AI suggestion vs threshold, fair-play checks, panel decisions and reward milestones. */
export function ProgrammeCard({ detail, onChanged }: { detail: IdeaDetail; onChanged: () => void }) {
  const p = detail.innovation?.programme
  if (!p) return null
  const elig = p.eligibility
  return (
    <div className="space-y-5">
      <Card className="gap-4 py-5">
        <CardHeader className="px-5 sm:px-6">
          <CardTitle className="flex flex-wrap items-center gap-2 text-base"><Trophy className="size-4" /> {p.name}
            <Badge variant={p.valid ? "default" : "outline"}>{p.status_label ?? "Waiting for the panel"}</Badge>
          </CardTitle>
          <CardDescription>{p.validity_definition} The panel decides; the AI only suggests. Programme version {p.version}.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 px-5 sm:px-6">
          <SlaLine p={p} />
          <div className="flex items-start gap-2 rounded-xl bg-[#EEF2FF] px-3 py-2 text-sm"><Sparkles className="mt-0.5 size-4 shrink-0" aria-hidden />{p.ai.label}</div>
          <ul className="space-y-3">
            <CheckRow icon={ListChecks} label="Backlog (new ideas only)" rec={elig.backlog} empty="Not checked yet" />
            <CheckRow icon={Copy} label="Duplicates (first in wins)" rec={elig.duplicate} empty="Not checked yet" />
            {(elig.customer?.required || elig.customer?.status) && <CheckRow icon={ShieldCheck} label={`Customer approval${elig.customer?.customers?.length ? " (" + elig.customer.customers.join(", ") + ")" : ""}`} rec={elig.customer} empty="Not needed" />}
          </ul>
          <div className="text-muted-foreground text-xs">Panel: {p.panel.map((m) => m.name).join(", ") || "no members yet (an administrator adds them)"}</div>
          {p.conflicted && <Alert><AlertTriangle className="size-4" /><AlertDescription>You are on this innovation&apos;s team, so you sit out of its panel decisions and rewards.</AlertDescription></Alert>}
        </CardContent>
      </Card>
      {p.can_decide && <EligibilityForm detail={detail} onChanged={onChanged} />}
      {p.can_decide && <DecisionForm detail={detail} p={p} onChanged={onChanged} />}
      <DecisionHistory p={p} />
      <RewardsCard detail={detail} p={p} onChanged={onChanged} />
    </div>
  )
}

function EligibilityForm({ detail, onChanged }: { detail: IdeaDetail; onChanged: () => void }) {
  const [check, setCheck] = useState<"backlog" | "duplicate" | "customer">("backlog")
  const [status, setStatus] = useState("clear")
  const [other, setOther] = useState("")
  const [reference, setReference] = useState("")
  const [note, setNote] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const options: Record<string, [string, string][]> = {
    backlog: [["clear", "Not in the backlog or plans"], ["in_backlog", "Already planned / in backlog"]],
    duplicate: [["none", "No earlier duplicate"], ["duplicate_of", "Same idea as another submission"]],
    customer: [["not_needed", "No customer system involved"], ["pending", "Approval needed, not yet obtained"], ["approved", "Customer approved (recorded by me)"], ["declined", "Customer declined"]],
  }
  const save = async () => {
    setBusy(true); setError("")
    try {
      await apiFetch(`/api/ideas/${detail.idea.id}/eligibility`, { method: "POST", body: JSON.stringify({ check, status, note, reference: reference || null, other_idea_id: other || null }) })
      setNote(""); setReference(""); setOther(""); onChanged()
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <Card className="gap-3 py-5">
      <CardHeader className="px-5 sm:px-6"><CardTitle className="flex items-center gap-2 text-base"><ListChecks className="size-4" /> Record an eligibility check</CardTitle>
        <CardDescription>Nothing is merged automatically: a duplicate is referred to the earliest submission.</CardDescription></CardHeader>
      <CardContent className="space-y-3 px-5 sm:px-6">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5"><Label>Check</Label>
            <Select value={check} onValueChange={(v) => { setCheck(v as typeof check); setStatus(options[v][0][0]) }}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="backlog">Backlog (new ideas only)</SelectItem><SelectItem value="duplicate">Duplicates (first in wins)</SelectItem><SelectItem value="customer">Customer approval</SelectItem></SelectContent>
            </Select></div>
          <div className="space-y-1.5"><Label>Finding</Label>
            <Select value={status} onValueChange={setStatus}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>{options[check].map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
            </Select></div>
        </div>
        {check === "duplicate" && status === "duplicate_of" && <div className="space-y-1.5"><Label htmlFor="dup">Other idea id</Label><Input id="dup" value={other} onChange={(e) => setOther(e.target.value.toUpperCase())} placeholder="IDEA-012" /></div>}
        {check === "backlog" && status === "in_backlog" && <div className="space-y-1.5"><Label htmlFor="ref">Backlog item</Label><Input id="ref" value={reference} onChange={(e) => setReference(e.target.value)} placeholder="e.g. PMO-142 or a link" /></div>}
        <div className="space-y-1.5"><Label htmlFor="enote">What you checked</Label><Textarea id="enote" rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Searched the Q1 backlog and the idea list" /></div>
        {error && <p className="text-destructive text-sm">{error}</p>}
        <Button onClick={save} disabled={busy || note.trim().length < 3}>Record check</Button>
      </CardContent>
    </Card>
  )
}

function DecisionForm({ detail, p, onChanged }: { detail: IdeaDetail; p: Prog; onChanged: () => void }) {
  const ev = detail.evaluation
  const aiByKey = useMemo(() => Object.fromEntries((ev?.rubric_version === p.rubric_version ? ev?.report?.criteria ?? [] : []).map((c) => [c.key, c])), [ev, p.rubric_version])
  const [ratings, setRatings] = useState<Record<string, number | null>>(() => Object.fromEntries(p.rubric.map((c) => [c.key, null])))
  const [outcome, setOutcome] = useState(p.valid ? "approved_for_poc" : "valid")
  const [reason, setReason] = useState("")
  const [evidence, setEvidence] = useState("")
  const [conflict, setConflict] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const complete = p.rubric.every((c) => ratings[c.key] != null)
  const score = complete ? Math.round(p.rubric.reduce((s, c) => s + c.weight * (ratings[c.key] ?? 0) / 5, 0) * 10) / 10 : null
  const save = async () => {
    setBusy(true); setError("")
    const r = Object.fromEntries(Object.entries(ratings).filter(([, v]) => v != null))
    try {
      await apiFetch(`/api/ideas/${detail.idea.id}/panel-decision`, { method: "POST", body: JSON.stringify({
        outcome, reason, ratings: Object.keys(r).length ? r : null, evidence: evidence || null, conflict_note: conflict || null }) })
      setReason(""); setEvidence(""); setConflict(""); onChanged()
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <Card className="gap-3 py-5">
      <CardHeader className="px-5 sm:px-6"><CardTitle className="flex items-center gap-2 text-base"><Gavel className="size-4" /> Panel decision</CardTitle>
        <CardDescription>Rate each criterion yourself (the AI suggestion is shown for reference). The score is calculated as Σ rating × weight ÷ 5. &quot;Valid&quot; needs every criterion rated and {p.threshold} or more.</CardDescription></CardHeader>
      <CardContent className="space-y-4 px-5 sm:px-6">
        <div className="space-y-2">
          {p.rubric.map((c) => (
            <div key={c.key} className="grid items-center gap-2 sm:grid-cols-[minmax(0,1fr)_auto]">
              <div className="min-w-0 text-sm"><span className="font-medium">{c.label}</span> <span className="text-muted-foreground">· {c.weight}%</span>
                {c.description && <span className="text-muted-foreground block text-xs">{c.description}</span>}
                {aiByKey[c.key] && <span className="text-muted-foreground block text-xs">AI suggests {aiByKey[c.key].rating ?? "Unknown"}{aiByKey[c.key].rating ? "/5" : ""}</span>}</div>
              <div className="flex gap-1" role="radiogroup" aria-label={`${c.label} rating`}>
                {[1, 2, 3, 4, 5].map((n) => (
                  <button key={n} type="button" role="radio" aria-checked={ratings[c.key] === n}
                    onClick={() => setRatings({ ...ratings, [c.key]: ratings[c.key] === n ? null : n })}
                    className={cn("size-8 rounded-lg border text-sm tabular-nums", ratings[c.key] === n ? "bg-navy border-navy text-white" : "hover:bg-muted")}>{n}</button>
                ))}
              </div>
            </div>
          ))}
          <div className="flex items-center justify-between rounded-xl border px-3 py-2 text-sm">
            <span>Panel score</span>
            <span className={cn("font-semibold tabular-nums", score != null && (score >= p.threshold ? "text-teal" : "text-amber-700"))}>
              {score != null ? `${score} / 100 (threshold ${p.threshold})` : "Rate every criterion to see a score"}</span>
          </div>
        </div>
        <div className="space-y-1.5"><Label>Outcome</Label>
          <Select value={outcome} onValueChange={setOutcome}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>{Object.entries(OUTCOME_LABELS).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent>
          </Select></div>
        <div className="space-y-1.5"><Label htmlFor="reason">Reason</Label><Textarea id="reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why, in a sentence or two. The submitter sees it." /></div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5"><Label htmlFor="evi">Evidence relied on (optional)</Label><Input id="evi" value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="e.g. Demo on 9 Dec, test log" /></div>
          <div className="space-y-1.5"><Label htmlFor="coi">Conflicts declared (optional)</Label><Input id="coi" value={conflict} onChange={(e) => setConflict(e.target.value)} placeholder="e.g. Kavya sat out (same squad)" /></div>
        </div>
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        <Button onClick={save} disabled={busy || reason.trim().length < 3}>Record decision</Button>
      </CardContent>
    </Card>
  )
}

function DecisionHistory({ p }: { p: Prog }) {
  if (!p.decisions.length) return null
  return (
    <Card className="gap-3 py-5">
      <CardHeader className="px-5 sm:px-6"><CardTitle className="flex items-center gap-2 text-base"><BadgeCheck className="size-4" /> Panel decisions</CardTitle></CardHeader>
      <CardContent className="px-5 sm:px-6">
        <ol className="space-y-3">
          {[...p.decisions].reverse().map((d) => (
            <li key={d.id} className="rounded-xl border p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2"><Badge variant="secondary">{OUTCOME_LABELS[d.outcome] ?? d.outcome}</Badge>
                <span className="font-medium">{d.actor_name}</span><span className="text-muted-foreground text-xs">{fmtDate(d.created_at)} · version {d.revision} · programme v{d.programme_version}</span></div>
              <p className="mt-1.5">{d.reason}</p>
              <div className="text-muted-foreground mt-1 text-xs">
                {d.panel_score != null ? `Panel score ${d.panel_score}/100 (threshold ${d.threshold}). ` : ""}
                {d.ai_score != null ? `AI suggestion ${d.ai_score} (reference only). ` : ""}
                {d.evidence ? `Evidence: ${d.evidence}. ` : ""}{d.conflict_note ? `Conflicts: ${d.conflict_note}.` : ""}
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}

function RewardsCard({ detail, p, onChanged }: { detail: IdeaDetail; p: Prog; onChanged: () => void }) {
  const [reason, setReason] = useState("")
  const [refs, setRefs] = useState<Record<number, string>>({})
  const [error, setError] = useState("")
  const byKey: Record<string, Reward | undefined> = Object.fromEntries(p.rewards_awarded.filter((r) => r.status !== "declined").map((r) => [r.milestone, r]))
  const decide = async (milestone: string, decision: "approve" | "decline") => {
    setError("")
    try { await apiFetch(`/api/ideas/${detail.idea.id}/rewards`, { method: "POST", body: JSON.stringify({ milestone, decision, reason }) }); setReason(""); onChanged() }
    catch (e) { setError((e as Error).message) }
  }
  const fulfil = async (id: number) => {
    setError("")
    try { await apiFetch(`/api/rewards/${id}/fulfil`, { method: "POST", body: JSON.stringify({ reference: refs[id] ?? "" }) }); onChanged() }
    catch (e) { setError((e as Error).message) }
  }
  return (
    <Card className="gap-3 py-5">
      <CardHeader className="px-5 sm:px-6"><CardTitle className="flex items-center gap-2 text-base"><Gift className="size-4" /> Rewards and recognition</CardTitle>
        <CardDescription>{p.rewards_note} Only the panel approves rewards; an AI score never does.</CardDescription></CardHeader>
      <CardContent className="space-y-3 px-5 sm:px-6">
        <ul className="space-y-3">
          {p.rewards.map((rule) => {
            const r = byKey[rule.key]
            return (
              <li key={rule.key} className={cn("rounded-xl border p-3 text-sm", r && "border-teal/50 bg-[#E6F8F6]")}>
                <div className="flex flex-wrap items-center gap-2">
                  {r ? <Check className="text-teal size-4" /> : rule.key === "rolled_out" ? <Rocket className="text-muted-foreground size-4" /> : <Trophy className="text-muted-foreground size-4" />}
                  <span className="font-medium">{rule.stage}</span><span className="text-muted-foreground">· {rule.label} · {inrOrUndisclosed(rule.amount_inr)}</span>
                  {r && <Badge variant="outline">{r.status === "fulfilled" ? `Fulfilled (${r.fulfilment_ref})` : "Approved"}</Badge>}
                </div>
                {r && (
                  <div className="mt-2 space-y-1">
                    <div className="text-muted-foreground text-xs">Approved by {r.decided_by_name}, {fmtDate(r.decided_at)}: {r.reason}</div>
                    <ul className="text-xs">{r.allocations.map((a) => (
                      <li key={a.id}>{a.name}: {a.status === "allocated" ? `${Math.round(a.share * 1000) / 10}% · ${inrOrUndisclosed(a.amount_inr)}` : <span className="text-amber-700">not eligible ({a.excluded_reason})</span>}</li>
                    ))}</ul>
                    {p.can_decide && r.status === "approved" && (
                      <div className="flex gap-2 pt-1"><Input className="h-8" value={refs[r.id] ?? ""} onChange={(e) => setRefs({ ...refs, [r.id]: e.target.value })} placeholder="Voucher or payment reference" />
                        <Button size="sm" variant="outline" disabled={(refs[r.id] ?? "").trim().length < 2} onClick={() => fulfil(r.id)}>Mark fulfilled</Button></div>
                    )}
                  </div>
                )}
                {!r && p.can_decide && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button size="sm" disabled={reason.trim().length < 3} onClick={() => decide(rule.key, "approve")}>Approve</Button>
                    <Button size="sm" variant="ghost" disabled={reason.trim().length < 3} onClick={() => decide(rule.key, "decline")}>Decline</Button>
                    <span className="text-muted-foreground self-center text-xs">Needs: {OUTCOME_LABELS[rule.requires] ?? rule.requires}</span>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
        {p.can_decide && <div className="space-y-1.5"><Label htmlFor="rreason">Reason for the reward decision</Label><Input id="rreason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Valid idea accepted at the 12 Dec panel" /></div>}
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      </CardContent>
    </Card>
  )
}
