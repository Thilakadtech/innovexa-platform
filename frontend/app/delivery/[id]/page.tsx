"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CheckCircle2, Lock, Play, ShieldCheck, Undo2, UserPlus, Users, X } from "lucide-react";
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
import { deliveryApi, fmtDate, inr, pct, todayIso, type Health, type InitiativeDetail, type Measurement, type Roi } from "@/lib/delivery";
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
  const canApproveTarget = (hasRole(me, "DEP", "LDR") || !!me?.is_manager) && me?.id !== i?.owner_id;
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
        <CardHeader>
          <CardTitle>Benefits: baseline, target and actuals</CardTitle>
          <CardDescription>Only verified results count toward impact.</CardDescription>
        </CardHeader>
        <CardContent>
          {i.metrics.length === 0 && <p className="text-sm text-muted-foreground">No benefit metrics yet.</p>}
          {i.metrics.map((m) => (
            <div key={m.id} className="grid gap-4 border-b py-4 md:grid-cols-[1fr_260px]">
              <div className="space-y-2">
                <div><span className="font-medium">{m.name}</span> <span className="text-xs text-muted-foreground">({m.unit}, {m.direction === "decrease" ? "lower is better" : "higher is better"}{m.recurring ? ", recurring" : ", one-time"})</span></div>
                <dl className="grid grid-cols-[110px_1fr] gap-x-2 gap-y-0.5 text-xs sm:grid-cols-[130px_1fr]">
                  <dt className="text-muted-foreground">Baseline</dt><dd>{fmtNum(m.baseline) ?? <span className="text-amber-700">unavailable: {m.baseline_unavailable_reason}</span>} {m.baseline_period && `· ${m.baseline_period}`} {m.evidence_ref && `· ${m.evidence_ref}`}</dd>
                  <dt className="text-muted-foreground">Target</dt><dd>{fmtNum(m.planned)} {m.target_period && `· ${m.target_period}`} · {m.planned_source}{" "}
                    {m.target_status === "approved"
                      ? <Badge variant="outline" className="border-green-200 bg-green-50 px-1.5 py-0 text-[10px] text-success">approved by {m.target_approved_by}</Badge>
                      : <><Badge variant="outline" className="border-amber-200 bg-amber-50 px-1.5 py-0 text-[10px] text-amber-800">provisional</Badge>
                        {canApproveTarget && <button type="button" className="text-navy ml-2 text-xs font-medium underline underline-offset-2" onClick={() => act(deliveryApi.approveTarget(m.id))}>Approve target</button>}</>}</dd>
                  {m.contributor_estimate && <><dt className="text-muted-foreground">Contributor estimate</dt><dd className="italic">{m.contributor_estimate}</dd></>}
                  {m.ai_projection && <><dt className="text-muted-foreground">AI projection</dt><dd className="italic">{m.ai_projection}</dd></>}
                  {m.assumptions && <><dt className="text-muted-foreground">Assumptions</dt><dd>{m.assumptions}</dd></>}
                  <dt className="text-muted-foreground">Verified</dt><dd className="font-medium">{fmtNum(m.verified_actual) ?? "–"} {m.verified_attainment_pct != null && `· ${pct(m.verified_attainment_pct)} of target improvement`}</dd>
                  {m.attainment_note && <><dt className="text-muted-foreground">Attainment</dt><dd className="text-muted-foreground">{m.attainment_note}</dd></>}
                </dl>
                <Progress value={Math.max(0, Math.min(100, m.verified_attainment_pct ?? 0))} className="h-2" />
                <div className="space-y-1.5">
                  {m.measurements.map((x) => <MeasurementRow key={x.id} x={x} unit={m.unit} onVerify={(acc, note) => act(deliveryApi.verify(x.id, acc, note))} />)}
                </div>
                {edit && i.stage !== "planning" && (
                  <form className="grid items-end gap-2 sm:grid-cols-[1fr_1fr_1fr_1fr_auto]"
                    onSubmit={(e) => { const { data, form } = fd(e); act(deliveryApi.addMeasurement(m.id, { on: data.on, value: Number(data.value), period: data.period, evidence_ref: data.evidence_ref }), form); }}>
                    <div className="grid gap-1.5"><Label htmlFor={`v-${m.id}`}>Actual</Label><Input id={`v-${m.id}`} name="value" type="number" step="any" required /></div>
                    <div className="grid gap-1.5"><Label htmlFor={`p-${m.id}`}>Period</Label><Input id={`p-${m.id}`} name="period" placeholder="e.g. Dec 2026" required /></div>
                    <div className="grid gap-1.5"><Label htmlFor={`e-${m.id}`}>Evidence</Label><Input id={`e-${m.id}`} name="evidence_ref" placeholder="e.g. E-005-B" required /></div>
                    <div className="grid gap-1.5"><Label htmlFor={`d-${m.id}`}>Date</Label><Input id={`d-${m.id}`} name="on" type="date" defaultValue={todayIso()} required /></div>
                    <Button type="submit" variant="outline">Report</Button>
                  </form>
                )}
              </div>
              <MetricChart m={m} />
            </div>
          ))}
          {edit && (
            <details className="mt-3">
              <summary className="cursor-pointer text-sm text-muted-foreground">Add benefit metric</summary>
              <form className="mt-2 grid items-end gap-2 sm:grid-cols-3"
                onSubmit={(e) => {
                  const { data, form } = fd(e);
                  act(deliveryApi.addMetric(id, {
                    name: data.name, unit: data.unit, direction: data.direction as "increase" | "decrease",
                    baseline: num(data.baseline), baseline_period: data.baseline_period,
                    baseline_unavailable_reason: data.baseline_unavailable_reason || null,
                    planned: Number(data.planned), target_period: data.target_period,
                    contributor_estimate: data.contributor_estimate, evidence_ref: data.evidence_ref,
                    assumptions: data.assumptions, drives_roi: data.drives_roi === "on",
                  }), form);
                }}>
                <div className="grid gap-1.5"><Label htmlFor="mt-name">Name</Label><Input id="mt-name" name="name" required /></div>
                <div className="grid gap-1.5"><Label htmlFor="mt-unit">Unit</Label><Input id="mt-unit" name="unit" placeholder="hours/month, %, INR/month" required /></div>
                <div className="grid gap-1.5"><Label>Direction</Label>
                  <Select name="direction" defaultValue="decrease">
                    <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                    <SelectContent><SelectItem value="increase">Higher is better</SelectItem><SelectItem value="decrease">Lower is better</SelectItem></SelectContent>
                  </Select>
                </div>
                <div className="grid gap-1.5"><Label htmlFor="mt-base">Baseline</Label><Input id="mt-base" name="baseline" type="number" step="any" /></div>
                <div className="grid gap-1.5"><Label htmlFor="mt-bp">Baseline period</Label><Input id="mt-bp" name="baseline_period" placeholder="per month (Oct 2026)" /></div>
                <div className="grid gap-1.5"><Label htmlFor="mt-why">No baseline? Why</Label><Input id="mt-why" name="baseline_unavailable_reason" /></div>
                <div className="grid gap-1.5"><Label htmlFor="mt-plan">Agreed target</Label><Input id="mt-plan" name="planned" type="number" step="any" required /></div>
                <div className="grid gap-1.5"><Label htmlFor="mt-tp">Target period</Label><Input id="mt-tp" name="target_period" placeholder="per month" /></div>
                <div className="grid gap-1.5"><Label htmlFor="mt-ev">Baseline evidence</Label><Input id="mt-ev" name="evidence_ref" placeholder="E-005-A" /></div>
                <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="mt-ce">Contributor estimate (kept separate)</Label><Input id="mt-ce" name="contributor_estimate" /></div>
                <div className="grid gap-1.5"><Label htmlFor="mt-as">Assumptions</Label><Input id="mt-as" name="assumptions" /></div>
                <div className="flex items-center gap-2 sm:col-span-2"><Checkbox id="mt-roi" name="drives_roi" /><Label htmlFor="mt-roi">Use for the ROI scenario (hours per week)</Label></div>
                <Button type="submit">Add metric</Button>
              </form>
            </details>
          )}
        </CardContent>
      </Card>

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
        <CardHeader><CardTitle>Progress &amp; blockers</CardTitle></CardHeader>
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
    </div>
  );
}

function MeasurementRow({ x, unit, onVerify }: { x: Measurement; unit: string; onVerify: (accept: boolean, note: string) => void }) {
  const [note, setNote] = useState("");
  const tone = x.verification === "verified" ? "border-green-200 text-success" : x.verification === "returned" ? "border-rose-200 text-rose-700" : "border-amber-200 text-amber-800";
  return (
    <div className="rounded-md border p-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <b className="text-sm">{fmtNum(x.value)} {unit}</b>
        <span>{x.period || fmtDate(x.on)}</span>
        <span className="text-muted-foreground">evidence {x.evidence_ref || "–"} · reported by {x.reported_by || "–"}</span>
        <Badge variant="outline" className={tone}>{x.verification}{x.verified_by ? ` by ${x.verified_by}` : ""}</Badge>
      </div>
      {x.verification_note && <p className="mt-1 text-muted-foreground">{x.verification_note}</p>}
      {x.can_verify && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Input className="h-8 max-w-sm text-xs" value={note} onChange={(e) => setNote(e.target.value)} placeholder="What you checked (required to return)" />
          <Button size="sm" onClick={() => onVerify(true, note)}><ShieldCheck /> Verify</Button>
          <Button size="sm" variant="outline" disabled={!note.trim()} onClick={() => onVerify(false, note)}><Undo2 /> Return</Button>
        </div>
      )}
    </div>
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

/** Readable numbers (Indian grouping), or null so callers can show a fallback. */
function fmtNum(v: number | null | undefined) {
  return v == null ? null : v.toLocaleString("en-IN", { maximumFractionDigits: 2 })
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
