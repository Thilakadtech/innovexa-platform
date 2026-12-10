"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CheckCircle2, FileSearch, Lightbulb, Lock, Play, ShieldCheck, Undo2, UserPlus, Users, X, XCircle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { apiFetch, getSession, hasRole } from "@/lib/api";
import type { User } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { MetricChart } from "@/components/delivery/charts";
import { HEALTH, HealthBadge } from "@/components/delivery/health-badge";
import { StatusBadge } from "@/components/status-badge";
import { BaselineBadge, ResultBadge, StageTrack, TargetBadge, targetText } from "@/components/delivery/measure";
import {
  ACHIEVEMENT_STAGES, OUTCOME_CATEGORIES, deliveryApi, fmtDate, fmtNum, inr, pct, todayIso,
  type AchievementStage, type BaselineStatus, type Health, type InitiativeDetail, type Measurement, type Metric,
  type Outcome, type OutcomeCategory, type Roi, type Suggestions, type VerifyDecision,
} from "@/lib/delivery";
import type { IdeaStatus } from "@/lib/types";

const fd = (e: React.FormEvent<HTMLFormElement>) => {
  e.preventDefault();
  const form = e.currentTarget;
  const data = Object.fromEntries(new FormData(form)) as Record<string, string>;
  return { data, form };
};
const num = (v: string | undefined) => (v === undefined || v === "" ? null : Number(v));

export default function InitiativePage() {
  const id = Number(useParams<{ id: string }>().id);
  const [i, setI] = useState<InitiativeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<Health>("on_track");
  const [completion, setCompletion] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let alive = true;
    deliveryApi.initiative(id)
      .then((d) => { if (alive) { setI(d); setHealth(d.health); } })
      .catch((err: Error) => alive && setError(err.message));
    return () => { alive = false; };
  }, [id, version]);

  const me = getSession();
  const canApproveTarget = i?.can_review_target ?? ((hasRole(me, "DEP", "LDR") || !!me?.is_manager) && me?.id !== i?.owner_id);
  const act = async (p: Promise<unknown>, form?: HTMLFormElement) => {
    setError(null);
    try { await p; form?.reset(); setVersion((v) => v + 1); } catch (err) { setError((err as Error).message); }
  };

  if (!i) return <p className="p-8 text-muted-foreground">{error ?? "Loading…"}</p>;
  const edit = !!i.can_edit;
  const a = i.assumptions;

  return (
    <div className="grid gap-4">
      <Link href="/delivery" className="text-sm text-muted-foreground hover:underline">← Initiatives &amp; impact</Link>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-[28px]">{i.title}</h1>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          {i.source_idea_ids.map((s) => (
            <Link key={s} href={`/ideas/${s}`} className="flex items-center gap-1"><Badge variant="secondary">{s}</Badge>
              {i.idea_statuses?.[s] && <StatusBadge status={i.idea_statuses[s] as IdeaStatus} />}</Link>
          ))}
        </div>
        <p className="mt-2 text-sm text-muted-foreground">{i.summary}</p>
      </div>
      <ObjectiveCard i={i} edit={edit} onSave={(d) => act(deliveryApi.updateInitiative(id, d))} />
      <Card>
        <CardHeader>
          <CardTitle>Innovation achievement stage</CardTitle>
          <CardDescription>What this initiative has demonstrated so far, confirmed by an independent reviewer from evidence. It sits alongside the lifecycle below and never advances on its own.</CardDescription>
        </CardHeader>
        <CardContent><StageTrack stage={i.achievement_stage} /></CardContent>
      </Card>
      {!edit && <Alert className="py-2"><Lock /><AlertDescription className="text-xs">View only. {i.owner} (owner) updates this; reviewers verify results.</AlertDescription></Alert>}
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}

      <Card>
        <CardContent className="flex flex-wrap gap-8 pt-6 text-sm">
          <Field label="Lead owner">{i.owner}{i.assigned_by && <div className="text-xs text-muted-foreground">assigned by {i.assigned_by}</div>}</Field>
          <Field label="Resources">{i.resource_note || "–"}</Field>
          <Field label="Start → target">{fmtDate(i.start_date)} → {fmtDate(i.target_date)}</Field>
          <Field label="Reported health"><HealthBadge health={i.health} /></Field>
          {i.suggested_health !== i.health && (
            <p className="basis-full border-l-2 border-primary pl-2 text-xs text-muted-foreground">
              System hint from milestone dates: {HEALTH[i.suggested_health].label}. The owner&apos;s reported health stands until they post an update.
            </p>
          )}
        </CardContent>
      </Card>

      <TeamCard initiative={i} edit={edit} onSave={(contributors) => act(deliveryApi.updateInitiative(id, { contributors }))} />

      <Card className="border-primary/30">
        <CardHeader>
          <CardTitle>Lifecycle</CardTitle>
          <CardDescription>
            {i.stage === "planning" && "Next: add a milestone and a metric with baseline and target, then start."}
            {i.stage === "in_implementation" && "In implementation. When every milestone is done, the owner records completion."}
            {i.stage === "implemented" && `Implemented: ${i.completion_note ?? ""} An independent verifier now checks the actuals; accepted evidence moves the idea to Impact Verified.`}
          </CardDescription>
        </CardHeader>
        {edit && i.stage !== "implemented" && (
          <CardContent className="flex flex-wrap items-end gap-3">
            {i.stage === "planning" && <Button onClick={() => act(deliveryApi.start(id))}><Play /> Start implementation</Button>}
            {i.stage === "in_implementation" && (
              <>
                <div className="grid min-w-0 flex-1 gap-1.5 sm:min-w-72"><Label htmlFor="done-note">Completion note</Label>
                  <Input id="done-note" value={completion} onChange={(e) => setCompletion(e.target.value)} placeholder="What was delivered and how it was checked" /></div>
                <Button disabled={completion.trim().length < 3} onClick={() => act(deliveryApi.complete(id, completion))}><CheckCircle2 /> Mark implemented</Button>
              </>
            )}
          </CardContent>
        )}
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3"><CardTitle>Milestones</CardTitle>
          {i.milestones.length > 0 && <span className="text-sm text-muted-foreground tabular-nums">{i.milestones.filter((m) => m.status === "done").length} of {i.milestones.length} done</span>}</CardHeader>
        <CardContent>
          {!i.milestones.length && <p className="text-sm text-muted-foreground">No milestones yet.</p>}
          {i.milestones.map((m) => (
            <div key={m.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b py-2.5 last:border-0">
              <Checkbox checked={m.status === "done"} aria-label={`Mark "${m.title}" done`} disabled={!edit}
                className="data-[state=checked]:bg-success data-[state=checked]:border-success data-[state=checked]:text-white disabled:opacity-100"
                onCheckedChange={(c) => act(deliveryApi.updateMilestone(m.id, { status: c ? "done" : "in_progress" }))} />
              <div className="min-w-0 flex-1">
                <div className={m.status === "done" ? "text-muted-foreground" : ""}>{m.title}</div>
                <div className="text-xs text-muted-foreground">{m.owner}</div>
              </div>
              <span className="text-xs text-muted-foreground">
                {m.status === "done" ? `done ${fmtDate(m.completed_on)}`
                  : m.overdue ? <span className="text-destructive">■ overdue, was due {fmtDate(m.due_date)}</span>
                  : `due ${fmtDate(m.due_date)}`}
              </span>
              {edit && m.status === "planned" && <Button size="sm" variant="outline" onClick={() => act(deliveryApi.updateMilestone(m.id, { status: "in_progress" }))}>Start</Button>}
              {m.status === "in_progress" && <Badge variant="outline">In progress</Badge>}
            </div>
          ))}
          {edit && (
            <form className="mt-3 grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]"
              onSubmit={(e) => { const { data, form } = fd(e); act(deliveryApi.addMilestone(id, { title: data.title, owner: data.owner, due_date: data.due_date }), form); }}>
              <div className="grid gap-1.5"><Label htmlFor="ms-title">New milestone</Label><Input id="ms-title" name="title" required /></div>
              <div className="grid gap-1.5"><Label htmlFor="ms-owner">Owner</Label><Input id="ms-owner" name="owner" /></div>
              <div className="grid gap-1.5"><Label htmlFor="ms-due">Due</Label><Input id="ms-due" name="due_date" type="date" required /></div>
              <Button type="submit">Add</Button>
            </form>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
          <div className="space-y-1.5">
            <CardTitle>Metrics: baseline, target, results and verification</CardTitle>
            <CardDescription>Owner-reported results are not verified results. Only results an independent verifier accepts count as delivered.</CardDescription>
          </div>
          {(edit || canApproveTarget) && <SuggestionsButton id={id} />}
        </CardHeader>
        <CardContent>
          {i.metrics.length === 0 && <p className="text-sm text-muted-foreground">No metrics yet. Add one below: it does not have to be financial.</p>}
          {i.metrics.map((m) => (
            <MetricBlock key={m.id} m={m} edit={edit} stage={i.stage} canApproveTarget={canApproveTarget} act={act} />
          ))}
          {edit && <AddMetricForm initiative={i} onSubmit={(d, form) => act(deliveryApi.addMetric(id, d), form)} />}
        </CardContent>
      </Card>

      <OutcomesCard i={i} edit={edit} act={act} />

      <Card>
        <CardHeader>
          <CardTitle>ROI scenario</CardTitle>
          <CardDescription>A what-if estimate, never counted as verified value.</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-6 sm:grid-cols-2">
            <RoiTable label="Planned scenario" r={i.roi_scenario_planned} />
            <RoiTable label="Scenario on verified hours" r={i.roi_scenario_verified} />
          </div>
          {edit && (
            <form key={JSON.stringify(a)} className="mt-4 grid items-end gap-2 sm:grid-cols-[repeat(4,1fr)_auto]"
              onSubmit={(e) => { const { data } = fd(e); act(deliveryApi.updateInitiative(id, Object.fromEntries(Object.entries(data).map(([k, v]) => [k, Number(v)])))); }}>
              <div className="grid gap-1.5"><Label htmlFor="a-cph">Cost per hour (INR)</Label><Input id="a-cph" name="cost_per_hour" type="number" defaultValue={a.cost_per_hour} /></div>
              <div className="grid gap-1.5"><Label htmlFor="a-init">Initial cost (INR)</Label><Input id="a-init" name="initial_cost" type="number" defaultValue={a.initial_cost} /></div>
              <div className="grid gap-1.5"><Label htmlFor="a-maint">Annual maintenance</Label><Input id="a-maint" name="annual_maintenance" type="number" defaultValue={a.annual_maintenance} /></div>
              <div className="grid gap-1.5"><Label htmlFor="a-weeks">Working weeks</Label><Input id="a-weeks" name="working_weeks" type="number" defaultValue={a.working_weeks} /></div>
              <Button type="submit" variant="outline">Recalculate</Button>
            </form>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Progress, risks &amp; blockers</CardTitle><CardDescription>Updates marked at risk or blocked are the initiative&apos;s current risks.</CardDescription></CardHeader>
        <CardContent>
          {edit && (
            <form className="grid gap-3 sm:grid-cols-[200px_1fr]"
              onSubmit={(e) => { const { data, form } = fd(e); act(deliveryApi.addUpdate(id, { health, note: data.note }), form); }}>
              <div className="grid gap-1.5"><Label>Health</Label>
                <Select value={health} onValueChange={(v: string) => setHealth(v as Health)}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>{(Object.keys(HEALTH) as Health[]).map((h) => <SelectItem key={h} value={h}>{HEALTH[h].label}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="grid gap-1.5"><Label htmlFor="u-note">Update</Label><Textarea id="u-note" name="note" rows={2} required placeholder="Progress, blockers, decisions needed" /></div>
              <div><Button type="submit">Post update</Button></div>
            </form>
          )}
          <div className="mt-4">
            {i.updates.map((u) => (
              <div key={u.id} className="border-b py-3 text-sm">
                <div className="flex items-center gap-2"><HealthBadge health={u.health} /><b>{u.author}</b><span className="text-xs text-muted-foreground">{fmtDate(u.on)}</span></div>
                <p className="mt-1">{u.note}</p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <ReviewHistory i={i} />
    </div>
  );
}

function MeasurementRow({ x, unit, edit, act }: { x: Measurement; unit: string; edit: boolean; act: Act }) {
  const tone = x.verification === "verified" ? "border-green-200 text-success" : x.verification === "returned" || x.verification === "rejected" ? "border-rose-200 text-rose-700" : "border-amber-200 text-amber-800";
  return (
    <div className="rounded-md border p-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <b className="text-sm">{fmtNum(x.value)} {unit}</b>
        <span>{x.period || fmtDate(x.on)}</span>
        <span className="text-muted-foreground">recorded {fmtDate(x.on)} · evidence {x.evidence_ref || "–"} · reported by {x.reported_by || "–"}</span>
        <Badge variant="outline" className={tone}>{x.verification_label ?? x.verification}{x.verified_by ? ` · ${x.verified_by}` : ""}{x.verified_at ? ` · ${fmtDate(x.verified_at.slice(0, 10))}` : ""}</Badge>
      </div>
      {x.note && <p className="mt-1">{x.note}</p>}
      {x.verification_note && <p className="mt-1 text-muted-foreground">Verifier: {x.verification_note}</p>}
      {x.can_verify && <VerifyBar onDecide={(d, note) => act(deliveryApi.verify(x.id, d, note))} />}
      {edit && x.verification === "needs_evidence" && <EvidenceForm onAdd={(ref, note) => act(deliveryApi.addMeasurementEvidence(x.id, ref, note))} />}
    </div>
  );
}

type Act = (p: Promise<unknown>, form?: HTMLFormElement) => Promise<void>;

/** Verifier decisions. Everything except "Verify" needs a comment. */
function VerifyBar({ onDecide, noEvidence = false }: { onDecide: (d: VerifyDecision, note: string) => void; noEvidence?: boolean }) {
  const [note, setNote] = useState("");
  const need = !note.trim();
  return (
    <div className="mt-2 grid gap-2">
      <Input className="h-8 max-w-xl text-xs" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Verification comment"
        placeholder="What you checked against the baseline, target, method and evidence (required unless verifying)" />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={noEvidence} title={noEvidence ? "Evidence required before this can be verified" : undefined} onClick={() => onDecide("verify", note)}><ShieldCheck /> Verify</Button>
        <Button size="sm" variant="outline" disabled={need} onClick={() => onDecide("request_evidence", note)}><FileSearch /> Request more evidence</Button>
        <Button size="sm" variant="outline" disabled={need} onClick={() => onDecide("return", note)}><Undo2 /> Return for correction</Button>
        <Button size="sm" variant="outline" disabled={need} className="text-destructive" onClick={() => onDecide("reject", note)}><XCircle /> Reject</Button>
      </div>
    </div>
  );
}

function EvidenceForm({ onAdd }: { onAdd: (ref: string, note: string) => void }) {
  const [ref, setRef] = useState(""), [note, setNote] = useState("");
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2 rounded-md bg-amber-50 p-2">
      <div className="grid gap-1"><Label className="text-xs">Evidence requested: add a reference</Label>
        <Input className="h-8 w-56 text-xs" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="Report, export, file or link" /></div>
      <Input className="h-8 min-w-40 flex-1 text-xs" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note for the verifier (optional)" aria-label="Note for the verifier" />
      <Button size="sm" disabled={ref.trim().length < 2} onClick={() => onAdd(ref, note)}>Add evidence</Button>
    </div>
  );
}

function MetricBlock({ m, edit, stage, canApproveTarget, act }: { m: Metric; edit: boolean; stage: string; canApproveTarget: boolean; act: Act }) {
  const [note, setNote] = useState("");
  const baseOk = m.baseline_status === "established" || m.baseline_status === "new_zero";
  const locked = m.measurements.some((x) => x.verification === "verified");
  return (
    <div className="grid gap-4 border-b py-4 md:grid-cols-[1fr_260px]">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{m.name}</span>
          {m.is_primary && <Badge variant="secondary" className="px-1.5 py-0 text-[10px]">Primary metric</Badge>}
          <Badge variant="outline" className="px-1.5 py-0 text-[10px]">{m.outcome_category_label}</Badge>
          <span className="text-xs text-muted-foreground">({m.unit}, {m.direction === "decrease" ? "lower is better" : m.direction === "increase" ? "higher is better" : "hit a value or range"}{m.recurring ? ", recurring" : ", one-time"})</span>
          <ResultBadge status={m.verification_status} />
        </div>
        <dl className="grid grid-cols-[120px_1fr] gap-x-2 gap-y-1 text-xs sm:grid-cols-[150px_1fr]">
          {m.expected_outcome && <><dt className="text-muted-foreground">Expected outcome</dt><dd>{m.expected_outcome}</dd></>}
          <dt className="text-muted-foreground">Measurement method</dt><dd>{m.measurement_method || <span className="text-amber-700">Not stated yet</span>}</dd>
          {m.evidence_required && <><dt className="text-muted-foreground">Evidence required</dt><dd>{m.evidence_required}</dd></>}
          <dt className="text-muted-foreground">Responsible verifier</dt><dd>{m.verifier || "Any authorised reviewer independent of the owner"}</dd>
          <dt className="text-muted-foreground">Baseline</dt>
          <dd className="space-y-0.5">
            <div className="flex flex-wrap items-center gap-1.5"><BaselineBadge status={m.baseline_status} />
              {baseOk && <span className="font-medium">{fmtNum(m.baseline)} {m.unit}</span>}
              {m.baseline_period && baseOk && <span>· {m.baseline_period}</span>}
              {baseOk && m.evidence_ref && <span className="text-muted-foreground">· evidence {m.evidence_ref}</span>}</div>
            {m.baseline_status === "new_zero" && m.baseline_note && <div className="text-muted-foreground">Why zero: {m.baseline_note}</div>}
            {m.baseline_status === "measuring" && <div>Measurement task: {m.baseline_task}{m.baseline_task_due && ` · due ${fmtDate(m.baseline_task_due)}`}</div>}
            {m.baseline_status === "unavailable" && <div className="text-rose-700">Reason: {m.baseline_unavailable_reason}. An improvement cannot be verified without a comparison.</div>}
          </dd>
          <dt className="text-muted-foreground">Target</dt>
          <dd className="space-y-1">
            <div className="flex flex-wrap items-center gap-1.5"><span className="font-medium">{targetText(m)}</span>
              {m.target_period && <span>· {m.target_period}</span>}{m.target_date && <span>· by {fmtDate(m.target_date)}</span>}
              {m.target_status && <TargetBadge status={m.target_status} />}
              {m.target_approved_by && <span className="text-muted-foreground">by {m.target_approved_by}</span>}</div>
            {m.target_status !== "approved" && <div className="text-muted-foreground">Not a committed company outcome until a reviewer approves the target and method.</div>}
            {m.target_review_note && <div className="text-muted-foreground">Reviewer: {m.target_review_note}</div>}
            {canApproveTarget && m.target_status !== "approved" && (
              <div className="flex flex-wrap items-center gap-2">
                <Input className="h-7 max-w-xs text-xs" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Comment on target and method (optional)" aria-label="Target review comment" />
                <Button size="sm" variant="outline" disabled={!baseOk && m.baseline_status !== "unavailable"} title={!baseOk && m.baseline_status !== "unavailable" ? "The baseline is not established yet" : undefined}
                  onClick={() => act(deliveryApi.approveTarget(m.id, "approve", note))}>Approve target and method</Button>
                {m.target_status === "proposed" && <Button size="sm" variant="ghost" onClick={() => act(deliveryApi.approveTarget(m.id, "provisional", note))}>Accept as provisional</Button>}
              </div>
            )}
          </dd>
          {m.contributor_estimate && <><dt className="text-muted-foreground">Contributor estimate</dt><dd className="italic">{m.contributor_estimate} (claim, not a result)</dd></>}
          {m.ai_projection && <><dt className="text-muted-foreground">AI projection</dt><dd className="italic">{m.ai_projection} (estimate, not a result)</dd></>}
          {m.assumptions && <><dt className="text-muted-foreground">Assumptions</dt><dd>{m.assumptions}</dd></>}
          <dt className="text-muted-foreground">Latest reported</dt>
          <dd>{m.actual != null ? <>{fmtNum(m.actual)} {m.unit} {m.actual_period && `· ${m.actual_period}`} <span className="text-muted-foreground">(owner-reported)</span></> : <span className="text-muted-foreground">No result reported yet</span>}</dd>
          <dt className="text-muted-foreground">Verified result</dt>
          <dd className="font-medium">{m.verified_actual != null
            ? <>{fmtNum(m.verified_actual)} {m.unit} · {m.verified_period}{m.verified_by && <span className="font-normal text-muted-foreground"> · verified by {m.verified_by}</span>}
              {m.verified_attainment_pct != null && ` · ${pct(m.verified_attainment_pct)} of planned improvement`}
              {m.verified_target_met != null && (m.verified_target_met ? " · target met" : " · target not met")}</>
            : <span className="font-normal text-muted-foreground">Not verified yet</span>}</dd>
        </dl>
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">How progress is calculated</summary>
          <p className="mt-1">{m.attainment_basis}</p>
          {m.attainment_note && <p className="mt-1 text-muted-foreground">{m.attainment_note}.</p>}
        </details>
        {m.verified_attainment_pct != null && <Progress value={Math.max(0, Math.min(100, m.verified_attainment_pct))} className="h-2" aria-label="Verified attainment" />}
        <div className="space-y-1.5">
          {m.measurements.map((x) => <MeasurementRow key={x.id} x={x} unit={m.unit} edit={edit} act={act} />)}
        </div>
        {edit && !locked && <BaselineForm m={m} onSave={(d) => act(deliveryApi.setBaseline(m.id, d))} />}
        {edit && stage !== "planning" && (
          <form className="grid items-end gap-2 sm:grid-cols-[1fr_1fr_1fr_1fr_auto]"
            onSubmit={(e) => { const { data, form } = fd(e); act(deliveryApi.addMeasurement(m.id, { on: data.on, value: Number(data.value), period: data.period, evidence_ref: data.evidence_ref, note: data.note }), form); }}>
            <div className="grid gap-1.5"><Label htmlFor={`v-${m.id}`}>Reported value</Label><Input id={`v-${m.id}`} name="value" type="number" step="any" required /></div>
            <div className="grid gap-1.5"><Label htmlFor={`p-${m.id}`}>Measurement period</Label><Input id={`p-${m.id}`} name="period" placeholder="e.g. Dec 2026" required /></div>
            <div className="grid gap-1.5"><Label htmlFor={`e-${m.id}`}>Evidence</Label><Input id={`e-${m.id}`} name="evidence_ref" placeholder="Report, export or link" required /></div>
            <div className="grid gap-1.5"><Label htmlFor={`d-${m.id}`}>Date recorded</Label><Input id={`d-${m.id}`} name="on" type="date" defaultValue={todayIso()} required /></div>
            <Button type="submit" variant="outline">Report result</Button>
            <div className="grid gap-1.5 sm:col-span-5"><Label htmlFor={`n-${m.id}`}>Explanation (optional)</Label><Input id={`n-${m.id}`} name="note" placeholder="Context the verifier should know" /></div>
          </form>
        )}
      </div>
      <MetricChart m={m} />
    </div>
  );
}

const BASELINE_CHOICES: { v: BaselineStatus; label: string }[] = [
  { v: "established", label: "A. Baseline exists: enter it with evidence" },
  { v: "measuring", label: "B. No baseline yet: create a measurement task" },
  { v: "new_zero", label: "C. New product or metric: starts at zero" },
  { v: "unavailable", label: "D. Cannot be established: record why" },
];

/** The four baseline situations. Fields shown depend on the situation; nothing is assumed. */
function BaselineFields({ status, prefix }: { status: BaselineStatus; prefix: string }) {
  return (
    <>
      {status === "established" && <>
        <div className="grid gap-1.5"><Label htmlFor={`${prefix}-bv`}>Baseline value</Label><Input id={`${prefix}-bv`} name="b_value" type="number" step="any" required /></div>
        <div className="grid gap-1.5"><Label htmlFor={`${prefix}-bp`}>Baseline period</Label><Input id={`${prefix}-bp`} name="b_period" placeholder="per month (Oct 2026)" /></div>
        <div className="grid gap-1.5"><Label htmlFor={`${prefix}-be`}>Baseline evidence</Label><Input id={`${prefix}-be`} name="b_evidence" placeholder="Report, log or survey reference" required /></div>
      </>}
      {status === "measuring" && <>
        <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor={`${prefix}-bt`}>Measurement task</Label><Input id={`${prefix}-bt`} name="b_task" placeholder="e.g. Time the manual process for two weeks" required /></div>
        <div className="grid gap-1.5"><Label htmlFor={`${prefix}-bd`}>Task due</Label><Input id={`${prefix}-bd`} name="b_due" type="date" /></div>
      </>}
      {status === "new_zero" && <div className="grid gap-1.5 sm:col-span-3"><Label htmlFor={`${prefix}-bz`}>Why zero is the real baseline</Label><Input id={`${prefix}-bz`} name="b_reason" placeholder="e.g. This revenue stream did not exist before" required /></div>}
      {status === "unavailable" && <div className="grid gap-1.5 sm:col-span-3"><Label htmlFor={`${prefix}-br`}>Why it cannot be established</Label><Input id={`${prefix}-br`} name="b_reason" required /></div>}
    </>
  );
}

const baselinePayload = (status: BaselineStatus, d: Record<string, string>) => ({
  status, value: status === "established" ? num(d.b_value) : null, period: d.b_period ?? "", evidence_ref: d.b_evidence ?? "",
  reason: d.b_reason ?? "", task: d.b_task ?? "", task_due: d.b_due || null,
});

function BaselineForm({ m, onSave }: { m: Metric; onSave: (d: ReturnType<typeof baselinePayload>) => void }) {
  const [status, setStatus] = useState<BaselineStatus>(m.baseline_status === "measuring" ? "established" : m.baseline_status === "not_established" ? "measuring" : m.baseline_status);
  return (
    <details className="text-xs">
      <summary className="cursor-pointer text-muted-foreground">{m.baseline_status === "measuring" ? "Record the measured baseline" : "Change the baseline"}</summary>
      <form className="mt-2 grid items-end gap-2 sm:grid-cols-3" onSubmit={(e) => { const { data } = fd(e); onSave(baselinePayload(status, data)); }}>
        <div className="grid gap-1.5 sm:col-span-3"><Label>Baseline situation</Label>
          <Select value={status} onValueChange={(v: string) => setStatus(v as BaselineStatus)}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>{BASELINE_CHOICES.map((c) => <SelectItem key={c.v} value={c.v}>{c.label}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <BaselineFields status={status} prefix={`bf-${m.id}`} />
        <div><Button type="submit" size="sm" variant="outline">Save baseline</Button></div>
        {m.target_status === "approved" && <p className="text-muted-foreground sm:col-span-3">Changing the baseline sends the approved target back for confirmation.</p>}
      </form>
    </details>
  );
}

type MetricBody = Parameters<typeof deliveryApi.addMetric>[1];

function AddMetricForm({ initiative, onSubmit }: { initiative: InitiativeDetail; onSubmit: (d: MetricBody, form: HTMLFormElement) => void }) {
  const [status, setStatus] = useState<BaselineStatus>("established");
  const [direction, setDirection] = useState<"increase" | "decrease" | "target">("decrease");
  const [category, setCategory] = useState<OutcomeCategory>("operational");
  const [verifier, setVerifier] = useState("none");
  const [people, setPeople] = useState<User[]>([]);
  useEffect(() => { apiFetch<User[]>("/api/users").then(setPeople).catch(() => {}); }, []);
  const verifiers = people.filter((p) => p.id !== initiative.owner_id && (p.roles.some((r) => r === "REV" || r === "DEP" || r === "LDR") || (p.roles.includes("SME") && p.sme_area === "financial")));
  return (
    <details className="mt-3">
      <summary className="cursor-pointer text-sm text-muted-foreground">Add a metric (measurement plan)</summary>
      <form className="mt-2 grid items-end gap-2 sm:grid-cols-3"
        onSubmit={(e) => {
          const { data, form } = fd(e);
          const b = baselinePayload(status, data);
          onSubmit({
            name: data.name, unit: data.unit, direction, outcome_category: category,
            kind: category === "financial" ? "financial" : "nonfinancial",
            expected_outcome: data.expected_outcome, measurement_method: data.measurement_method,
            evidence_required: data.evidence_required, verifier_id: verifier === "none" ? null : verifier,
            baseline_status: status, baseline: b.value, baseline_period: b.period, evidence_ref: b.evidence_ref,
            baseline_unavailable_reason: status === "unavailable" ? b.reason : null, baseline_note: status === "new_zero" ? b.reason : "",
            baseline_task: b.task, baseline_task_due: b.task_due,
            planned: Number(data.planned), target_max: num(data.target_max), target_period: data.target_period,
            target_date: data.target_date || null, contributor_estimate: data.contributor_estimate,
            assumptions: data.assumptions, drives_roi: data.drives_roi === "on", is_primary: data.is_primary === "on",
          }, form);
        }}>
        <p className="text-xs text-muted-foreground sm:col-span-3">Pick what really shows the outcome: hours, errors, satisfaction, adoption, revenue, or a feasibility result. A financial metric is not required.</p>
        <div className="grid gap-1.5"><Label htmlFor="mt-name">Metric</Label><Input id="mt-name" name="name" placeholder="e.g. Hours spent per task" required /></div>
        <div className="grid gap-1.5"><Label htmlFor="mt-unit">Unit</Label><Input id="mt-unit" name="unit" placeholder="hours/task, %, score (1-5), INR/month" required /></div>
        <div className="grid gap-1.5"><Label>Outcome category</Label>
          <Select value={category} onValueChange={(v: string) => setCategory(v as OutcomeCategory)}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>{(Object.keys(OUTCOME_CATEGORIES) as OutcomeCategory[]).map((c) => <SelectItem key={c} value={c}>{OUTCOME_CATEGORIES[c]}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="mt-exp">Expected outcome</Label><Input id="mt-exp" name="expected_outcome" placeholder="What changes if this works" /></div>
        <div className="grid gap-1.5"><Label>Direction</Label>
          <Select value={direction} onValueChange={(v: string) => setDirection(v as typeof direction)}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="increase">Higher is better</SelectItem><SelectItem value="decrease">Lower is better</SelectItem><SelectItem value="target">Hit a value or range</SelectItem></SelectContent>
          </Select>
        </div>
        <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="mt-method">Measurement method</Label><Input id="mt-method" name="measurement_method" placeholder="Source, formula and period, e.g. median hours from ticket open to close" required /></div>
        <div className="grid gap-1.5"><Label htmlFor="mt-evr">Evidence required</Label><Input id="mt-evr" name="evidence_required" placeholder="e.g. Tool export for the month" /></div>
        <div className="grid gap-1.5 sm:col-span-3"><Label>Baseline situation</Label>
          <Select value={status} onValueChange={(v: string) => setStatus(v as BaselineStatus)}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>{BASELINE_CHOICES.map((c) => <SelectItem key={c.v} value={c.v}>{c.label}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <BaselineFields status={status} prefix="mt" />
        <div className="grid gap-1.5"><Label htmlFor="mt-plan">{direction === "target" ? "Target (or range from)" : "Proposed target"}</Label><Input id="mt-plan" name="planned" type="number" step="any" required /></div>
        {direction === "target" && <div className="grid gap-1.5"><Label htmlFor="mt-max">Range to (optional)</Label><Input id="mt-max" name="target_max" type="number" step="any" /></div>}
        <div className="grid gap-1.5"><Label htmlFor="mt-tp">Target period</Label><Input id="mt-tp" name="target_period" placeholder="per month" /></div>
        <div className="grid gap-1.5"><Label htmlFor="mt-td">Target achievement date</Label><Input id="mt-td" name="target_date" type="date" /></div>
        <div className="grid gap-1.5"><Label>Responsible verifier</Label>
          <Select value={verifier} onValueChange={setVerifier}>
            <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="none">Any authorised reviewer</SelectItem>{verifiers.map((p) => <SelectItem key={p.id} value={p.id}>{p.name} · {p.department}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="mt-ce">Contributor estimate (kept separate, not a result)</Label><Input id="mt-ce" name="contributor_estimate" /></div>
        <div className="grid gap-1.5"><Label htmlFor="mt-as">Assumptions</Label><Input id="mt-as" name="assumptions" /></div>
        <div className="flex items-center gap-2"><Checkbox id="mt-primary" name="is_primary" /><Label htmlFor="mt-primary">Primary metric</Label></div>
        <div className="flex items-center gap-2 sm:col-span-2"><Checkbox id="mt-roi" name="drives_roi" /><Label htmlFor="mt-roi">Use for the ROI scenario (hours per week)</Label></div>
        <Button type="submit">Propose metric</Button>
      </form>
    </details>
  );
}

/** POCs, feasibility, learning and other outcomes: recognised with evidence, never as financial value. */
function OutcomesCard({ i, edit, act }: { i: InitiativeDetail; edit: boolean; act: Act }) {
  const [category, setCategory] = useState<OutcomeCategory>("technical");
  const [claim, setClaim] = useState<string>("none");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Learning, POC and other outcomes</CardTitle>
        <CardDescription>A working POC, a tested hypothesis or lessons learned are real achievements. They are recorded with evidence and verified independently, and they claim no financial value.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        {!i.outcomes.length && <p className="text-sm text-muted-foreground">No outcomes recorded yet.</p>}
        {i.outcomes.map((o) => <OutcomeRow key={o.id} o={o} edit={edit} act={act} />)}
        {edit && (
          <details className="pt-2">
            <summary className="cursor-pointer text-sm text-muted-foreground">Record an outcome</summary>
            <form className="mt-2 grid items-end gap-2 sm:grid-cols-3"
              onSubmit={(e) => {
                const { data, form } = fd(e);
                act(deliveryApi.addOutcome(i.id, { category, title: data.title, description: data.description, evidence_ref: data.evidence_ref,
                  achievement_stage: claim === "none" ? null : claim as AchievementStage, on: data.on }), form);
              }}>
              <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="oc-title">Outcome</Label><Input id="oc-title" name="title" placeholder="e.g. Working POC on 40 historical PRs" required /></div>
              <div className="grid gap-1.5"><Label>Category</Label>
                <Select value={category} onValueChange={(v: string) => setCategory(v as OutcomeCategory)}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>{(Object.keys(OUTCOME_CATEGORIES) as OutcomeCategory[]).map((c) => <SelectItem key={c} value={c}>{OUTCOME_CATEGORIES[c]}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="grid gap-1.5 sm:col-span-3"><Label htmlFor="oc-desc">What was shown or learned</Label><Textarea id="oc-desc" name="description" rows={2} /></div>
              <div className="grid gap-1.5"><Label htmlFor="oc-ev">Evidence</Label><Input id="oc-ev" name="evidence_ref" placeholder="Demo, test report, write-up" /></div>
              <div className="grid gap-1.5"><Label>Claims achievement stage</Label>
                <Select value={claim} onValueChange={setClaim}>
                  <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="none">No stage claim</SelectItem>{(Object.keys(ACHIEVEMENT_STAGES) as AchievementStage[]).map((s) => <SelectItem key={s} value={s}>{ACHIEVEMENT_STAGES[s]}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="grid gap-1.5"><Label htmlFor="oc-on">Date</Label><Input id="oc-on" name="on" type="date" defaultValue={todayIso()} /></div>
              <div className="sm:col-span-3"><Button type="submit">Record outcome</Button>
                <span className="ml-3 text-xs text-muted-foreground">It stays awaiting verification until an independent reviewer checks the evidence.</span></div>
            </form>
          </details>
        )}
      </CardContent>
    </Card>
  );
}

function OutcomeRow({ o, edit, act }: { o: Outcome; edit: boolean; act: Act }) {
  const tone = o.status === "verified" ? "border-green-200 bg-green-50 text-success" : o.status === "returned" || o.status === "rejected" ? "border-rose-200 bg-rose-50 text-rose-700" : "border-amber-200 bg-amber-50 text-amber-800";
  return (
    <div className="rounded-md border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{o.title}</span>
        <Badge variant="outline" className="px-1.5 py-0 text-[10px]">{o.category_label}</Badge>
        {o.achievement_stage_label && <Badge variant="secondary" className="px-1.5 py-0 text-[10px]">Claims: {o.achievement_stage_label}</Badge>}
        <Badge variant="outline" className={`px-1.5 py-0 text-[10px] ${tone}`}>{o.status_label}{o.verified_by ? ` · ${o.verified_by}` : ""}</Badge>
        {o.evidence_missing && o.status !== "verified" && <Badge variant="outline" className="border-amber-200 bg-amber-50 px-1.5 py-0 text-[10px] text-amber-800">Evidence required</Badge>}
      </div>
      {o.description && <p className="mt-1 text-xs">{o.description}</p>}
      <p className="mt-1 text-xs text-muted-foreground">{fmtDate(o.on)} · reported by {o.reported_by} · evidence {o.evidence_ref || "none yet"}</p>
      {o.verification_note && <p className="mt-1 text-xs text-muted-foreground">Verifier: {o.verification_note}</p>}
      {o.can_verify && <VerifyBar noEvidence={o.evidence_missing} onDecide={(d, note) => act(deliveryApi.verifyOutcome(o.id, d, note))} />}
      {edit && (o.status === "needs_evidence" || (o.status === "unverified" && o.evidence_missing)) && <EvidenceForm onAdd={(ref, note) => act(deliveryApi.addOutcomeEvidence(o.id, ref, note))} />}
    </div>
  );
}

/** Business objective and expected outcome (measurement plan, part 1). */
function ObjectiveCard({ i, edit, onSave }: { i: InitiativeDetail; edit: boolean; onSave: (d: Record<string, string>) => void }) {
  const [editing, setEditing] = useState(false);
  if (!edit && !i.business_objective && !i.expected_outcome) return null;
  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div className="space-y-1.5"><CardTitle>Business objective</CardTitle>
          <CardDescription>What the company wants from this initiative, agreed at kickoff.</CardDescription></div>
        {edit && !editing && <Button size="sm" variant="outline" onClick={() => setEditing(true)}>Edit</Button>}
      </CardHeader>
      <CardContent>
        {editing ? (
          <form className="grid gap-2" onSubmit={(e) => { const { data } = fd(e); onSave(data); setEditing(false); }}>
            <div className="grid gap-1.5"><Label htmlFor="obj">Business objective</Label><Textarea id="obj" name="business_objective" rows={2} defaultValue={i.business_objective} /></div>
            <div className="grid gap-1.5"><Label htmlFor="exp">Expected outcome</Label><Textarea id="exp" name="expected_outcome" rows={2} defaultValue={i.expected_outcome} /></div>
            <div className="flex gap-2"><Button type="submit" size="sm">Save</Button><Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button></div>
          </form>
        ) : (
          <dl className="grid gap-2 text-sm sm:grid-cols-[160px_1fr]">
            <dt className="text-muted-foreground">Objective</dt><dd>{i.business_objective || <span className="text-amber-700">Not set yet</span>}</dd>
            <dt className="text-muted-foreground">Expected outcome</dt><dd>{i.expected_outcome || <span className="text-muted-foreground">–</span>}</dd>
          </dl>
        )}
      </CardContent>
    </Card>
  );
}

/** Suggestions from the idea's existing AI assessment plus templates. Labelled; nothing is saved. */
function SuggestionsButton({ id }: { id: number }) {
  const [s, setS] = useState<Suggestions | null>(null);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const load = () => { setOpen((o) => !o); if (!s) deliveryApi.suggestions(id).then(setS).catch((e: Error) => setErr(e.message)); };
  return (
    <div className={open ? "basis-full" : ""}>
      <Button size="sm" variant="outline" onClick={load} aria-expanded={open}><Lightbulb /> {open ? "Hide suggestions" : "Suggest metrics"}</Button>
      {open && (
        <div className="mt-3 space-y-3 rounded-xl border border-dashed bg-muted/40 p-4 text-xs">
          {err && <p className="text-destructive">{err}</p>}
          {!s && !err && <p className="text-muted-foreground">Loading…</p>}
          {s && <>
            <p className="font-medium text-amber-800">Suggestion · {s.label}</p>
            {s.ai_value_reading.length > 0 && <Section title="What the AI assessment expected (potential, not a result)">
              {s.ai_value_reading.map((v, n) => <li key={n}>{v.idea_id}: {v.description}</li>)}</Section>}
            <Section title="Metrics you could use">{s.metrics.map((m) => <li key={m.name}><b>{m.name}</b> ({m.unit}, {m.direction === "decrease" ? "lower is better" : "higher is better"}, {OUTCOME_CATEGORIES[m.category]}). Baseline: {m.baseline_method}</li>)}</Section>
            <Section title="Outcomes that are not metrics">{s.non_metric_outcomes.map((o) => <li key={o.title}><b>{o.title}</b>: {o.evidence}</li>)}</Section>
            <Section title="Evidence to collect">{s.evidence_to_collect.map((e) => <li key={e}>{e}</li>)}</Section>
            <Section title="Setting the target">{s.target_approaches.map((e) => <li key={e}>{e}</li>)}</Section>
            <Section title="Risks in the measurement">{s.measurement_risks.map((e) => <li key={e}>{e}</li>)}</Section>
            <Section title="Questions for the owner">{s.questions.map((e) => <li key={e}>{e}</li>)}</Section>
          </>}
        </div>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <div><div className="font-medium">{title}</div><ul className="mt-1 list-disc space-y-0.5 pl-5">{children}</ul></div>;
}

const ACTION_LABELS: Record<string, string> = {
  reported: "Reported", verify: "Verified", reject: "Rejected", request_evidence: "Requested more evidence",
  return: "Returned for correction", evidence_added: "Added evidence", baseline: "Baseline", plan_proposed: "Metric proposed",
  plan_changed: "Plan changed", target_approved: "Target approved", target_provisional: "Target accepted as provisional",
};

/** Append-only review history: who decided what, when, with which evidence. */
function ReviewHistory({ i }: { i: InitiativeDetail }) {
  if (!i.review_history?.length) return null;
  const names: Record<string, string> = {};
  i.metrics.forEach((m) => { names[`metric-${m.id}`] = m.name; m.measurements.forEach((x) => { names[`measurement-${x.id}`] = `${m.name} (${x.period})`; }); });
  i.outcomes.forEach((o) => { names[`outcome-${o.id}`] = o.title; });
  return (
    <Card>
      <CardHeader><CardTitle>Measurement and verification history</CardTitle><CardDescription>Every report, evidence addition and decision, kept in order. Nothing is overwritten.</CardDescription></CardHeader>
      <CardContent>
        <ul className="max-h-80 space-y-2 overflow-auto text-xs">
          {i.review_history.map((e) => (
            <li key={e.id} className="border-b pb-2 last:border-0">
              <span className="font-medium">{ACTION_LABELS[e.action] ?? e.action}</span> · {names[`${e.subject}-${e.subject_id}`] ?? e.subject}
              <span className="text-muted-foreground"> · {e.actor} · {new Date(e.at).toLocaleString()}</span>
              {e.comment && <div>{e.comment}</div>}
              {e.evidence_ref && <div className="text-muted-foreground">Evidence: {e.evidence_ref}</div>}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <div><div className="text-xs text-muted-foreground">{label}</div><div className="mt-0.5">{children}</div></div>;
}

function RoiTable({ label, r }: { label: string; r: Roi | null }) {
  return (
    <div>
      <h3 className="mb-2 text-sm font-medium">{label}</h3>
      {!r ? <p className="text-sm text-muted-foreground">Needs an hours-per-week metric marked for the scenario and a cost per hour.</p> : (
        <dl className="grid grid-cols-2 gap-y-1 text-sm">
          <dt className="text-muted-foreground">Annual value (scenario)</dt><dd className="font-semibold tabular-nums">{inr(r.annual_benefit)}</dd>
          <dt className="text-muted-foreground">First-year net</dt><dd className="tabular-nums">{inr(r.net_first_year)}</dd>
          <dt className="text-muted-foreground">First-year ROI</dt><dd className="tabular-nums">{r.roi_pct == null ? "–" : `${r.roi_pct}%`}</dd>
          <dt className="text-muted-foreground">Payback</dt><dd className="tabular-nums">{r.payback_months == null ? "–" : `${r.payback_months} months`}</dd>
        </dl>
      )}
    </div>
  );
}



/** The owner builds the project team from the company's people. Stored as the initiative's contributors. */
function TeamCard({ initiative, edit, onSave }: { initiative: InitiativeDetail; edit: boolean; onSave: (contributors: string) => void }) {
  const team = (initiative.contributors || "").split(",").map((s) => s.trim()).filter(Boolean);
  const [people, setPeople] = useState<User[]>([]);
  const [pick, setPick] = useState("");
  useEffect(() => {
    if (edit) apiFetch<User[]>("/api/users").then(setPeople).catch(() => {});
  }, [edit]);
  const candidates = people.filter((p) => p.name !== initiative.owner && !team.includes(p.name)
    && p.roles.some((r) => r !== "ADM" && r !== "PLT"));
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Users className="size-5" /> Team</CardTitle>
        <CardDescription>{edit ? "Add the people who will build this with you." : `${initiative.owner} leads the project and builds the team.`}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap gap-2">
          <Badge>{initiative.owner} · lead</Badge>
          {team.map((n) => (
            <Badge key={n} variant="secondary" className="gap-1">
              {n}
              {edit && (
                <button type="button" aria-label={`Remove ${n}`} className="rounded-full hover:bg-black/10"
                  onClick={() => onSave(team.filter((x) => x !== n).join(", "))}><X className="size-3" /></button>
              )}
            </Badge>
          ))}
          {!team.length && !edit && <span className="text-sm text-muted-foreground">No team members yet.</span>}
        </div>
        {edit && (
          <div className="flex flex-wrap items-center gap-2">
            <Select value={pick} onValueChange={setPick}>
              <SelectTrigger className="w-64"><SelectValue placeholder="Choose a colleague" /></SelectTrigger>
              <SelectContent>
                {candidates.map((p) => <SelectItem key={p.id} value={p.name}>{p.name} · {p.department}</SelectItem>)}
              </SelectContent>
            </Select>
            <Button size="sm" variant="outline" disabled={!pick} onClick={() => { onSave([...team, pick].join(", ")); setPick(""); }}>
              <UserPlus /> Add to team
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
