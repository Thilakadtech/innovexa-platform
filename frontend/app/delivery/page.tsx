"use client";
import { PageHeader } from "@/components/page-header";
import { Paged } from "@/components/pagination";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RealisationChart } from "@/components/delivery/charts";
import { HEALTH, HealthBadge } from "@/components/delivery/health-badge";
import { KickoffDialog } from "@/components/delivery/kickoff-dialog";
import { StatusBadge } from "@/components/status-badge";
import { ImpactSummaryCard } from "@/components/delivery/impact-summary";
import { BaselineBadge, ResultBadge, StageTrack, TargetBadge, baselineText, targetText, verifiedText } from "@/components/delivery/measure";
import { getSession, hasRole } from "@/lib/api";
import { deliveryApi, fmtDate, fmtNum, inr, pct, type ApprovedIdea, type Dashboard, type DataQuality, type Health, type ImpactRow } from "@/lib/delivery";
import type { IdeaStatus } from "@/lib/types";

const DQ_LABELS: Record<string, string> = {
  missing_owner: "Approved without an owner", missing_baseline: "Missing baseline", provisional_target: "Provisional target",
  overdue_verification: "Overdue verification", overdue_milestone: "Overdue milestone",
};

/** Administration / data quality: gaps that make the numbers unreliable (analytics spec section 4). */
function DataQualityCard() {
  const [dq, setDq] = useState<DataQuality | null>(null);
  useEffect(() => { deliveryApi.dataQuality().then(setDq).catch(() => setDq(null)); }, []);
  if (!dq) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Data quality</CardTitle>
        <CardDescription>
          {dq.issues.length ? `${dq.issues.length} gaps make these numbers less reliable.` : "No gaps found."}
        </CardDescription>
      </CardHeader>
      {dq.issues.length > 0 && (
        <CardContent className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {Object.entries(dq.counts).map(([kind, n]) => <Badge key={kind} variant="outline">{DQ_LABELS[kind] ?? kind}: {n}</Badge>)}
          </div>
          <details className="group">
            <summary className="text-navy cursor-pointer text-sm font-medium hover:underline">Show details</summary>
            <ul className="text-muted-foreground mt-2 max-h-48 list-disc space-y-0.5 overflow-auto pl-5 text-xs">
              {dq.issues.map((x, n) => <li key={n}><span className="text-foreground">{DQ_LABELS[x.kind] ?? x.kind}</span> · {x.ref} · {x.detail}</li>)}
            </ul>
            <p className="text-muted-foreground mt-2 text-xs">Verification counts as overdue after {dq.thresholds.overdue_verification_days} days ({dq.thresholds.status}).</p>
          </details>
        </CardContent>
      )}
    </Card>
  );
}

export default function PortfolioPage() {
  const router = useRouter();
  const [data, setData] = useState<Dashboard | null>(null);
  const [approved, setApproved] = useState<ApprovedIdea[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    Promise.all([deliveryApi.dashboard(), deliveryApi.approvedIdeas()])
      .then(([d, a]) => { if (alive) { setData(d); setApproved(a); } })
      .catch((err: Error) => alive && setError(err.message));
    return () => { alive = false; };
  }, []);

  if (error) return <p className="p-8 text-destructive">Could not load portfolio data: {error}</p>;
  if (!data) return <p className="p-8 text-muted-foreground">Loading…</p>;
  const t = data.totals, k = data.kpis;
  const waiting = approved.filter((a) => !a.tracked);
  const open = (id: number) => router.push(`/delivery/${id}`);
  const pipeline = Object.entries(data.pipeline).filter(([, n]) => n > 0);

  return (
    <div className="grid gap-4">
      <PageHeader className="mb-2" title="Initiatives & impact" sub={`As of ${fmtDate(data.as_of)}${data.simulation_label ? ` · ${data.simulation_label}` : ""}`} />

      <section aria-label="Headline numbers" className="hero-navy relative overflow-hidden rounded-3xl p-2 text-white">
        <div className="relative grid gap-px overflow-hidden rounded-[20px] sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Decision turnaround (median)" value={k.decision_turnaround_days_median == null ? "–" : `${k.decision_turnaround_days_median} days`} note={data.kpi_basis?.decision_turnaround ?? `submission to first decision, ${k.decisions_count} decisions`} />
        <Stat label="Approval rate" value={pct(k.approval_rate_pct)} note={data.kpi_basis?.approval_rate ?? `approved ÷ (approved + rejected); ${k.parked} parked`} />
        <Stat label="Implementation rate" value={pct(k.implementation_rate_pct)} note={data.kpi_basis?.implementation_rate ?? "implemented, verified or closed ÷ approved"} />
        <Stat label="Owner coverage" value={pct(k.owner_coverage_pct)} note={(data.kpi_basis?.owner_coverage ? data.kpi_basis.owner_coverage + " " : "") + (k.approved_without_owner.length ? `Needs owner: ${k.approved_without_owner.join(", ")}` : "Every approved idea has an owner.")} />
        </div>
      </section>
      {data.impact_summary && <ImpactSummaryCard s={data.impact_summary} />}
      {hasRole(getSession(), "ADM", "LDR", "DEP") && <DataQualityCard />}

      <Card>
        <CardHeader><CardTitle>Initiatives</CardTitle><CardDescription>Approved ideas being delivered. Open one to update milestones or verify results.</CardDescription></CardHeader>
        <CardContent>
          <Paged items={data.initiatives}>{(page) => <>
          <ul className="divide-y md:hidden">
            {page.map((i) => (
              <li key={i.id}>
                <Link href={`/delivery/${i.id}`} className="block space-y-2 py-3 active:bg-muted">
                  <div className="flex items-start justify-between gap-3"><span className="font-medium">{i.title}</span><HealthBadge health={i.health} /></div>
                  <div className="text-xs text-muted-foreground">{i.owner} · <span className="capitalize">{i.stage.replace("_", " ")}</span> · {i.source_idea_ids.join(", ")}</div>
                  {i.business_objective && <p className="text-xs">{i.business_objective}</p>}
                  <div className="flex flex-wrap items-center gap-1.5 text-xs"><StageTrack stage={i.achievement_stage} compact />
                    {i.primary_metric && <><span className="text-muted-foreground">· {i.primary_metric.name}</span><ResultBadge status={i.primary_metric.verification_status} /></>}</div>
                  <div className="flex items-center gap-3"><Progress value={i.milestones_summary.progress_pct} className="h-2 flex-1" />
                    <span className="text-xs text-muted-foreground tabular-nums">{i.milestones_summary.done}/{i.milestones_summary.total}{i.milestones_summary.overdue ? <span className="text-destructive"> · {i.milestones_summary.overdue} overdue</span> : null}</span></div>
                </Link>
              </li>
            ))}
          </ul>
          <div className="hidden md:block">
          <Table>
            <TableHeader><TableRow>
              <TableHead>Initiative</TableHead><TableHead>Owner</TableHead><TableHead>Stage</TableHead><TableHead>Health</TableHead>
              <TableHead>Primary metric: baseline → target</TableHead><TableHead>Latest reported</TableHead><TableHead>Verified result</TableHead>
            </TableRow></TableHeader>
            <TableBody>
              {page.map((i) => {
                const m = i.milestones_summary, p = i.primary_metric;
                return (
                  <TableRow key={i.id} className="cursor-pointer align-top" onClick={() => open(i.id)}>
                    <TableCell className="max-w-72 whitespace-normal">
                      <Link href={`/delivery/${i.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>{i.title}</Link>
                      <div className="mt-1 flex flex-wrap gap-1">{i.source_idea_ids.map((s) => <Badge key={s} variant="secondary">{s}</Badge>)}</div>
                      {i.business_objective && <p className="mt-1 line-clamp-2 text-xs text-muted-foreground" title={i.business_objective}>{i.business_objective}</p>}
                    </TableCell>
                    <TableCell>{i.owner}</TableCell>
                    <TableCell className="whitespace-normal">
                      <StageTrack stage={i.achievement_stage} compact />
                      <div className="mt-1 text-xs capitalize text-muted-foreground">Lifecycle: {i.stage.replace("_", " ")}</div>
                      <div className="mt-1 text-xs text-muted-foreground">{m.done}/{m.total} milestones{m.overdue ? <span className="text-destructive"> · {m.overdue} overdue</span> : null}</div>
                    </TableCell>
                    <TableCell>
                      <HealthBadge health={i.health} />
                      {i.suggested_health !== i.health && <div className="mt-1 text-xs text-muted-foreground">System hint: {HEALTH[i.suggested_health].label}</div>}
                    </TableCell>
                    <TableCell className="max-w-64 whitespace-normal text-xs">
                      {!p ? <span className="text-muted-foreground">No metric defined yet</span> : <>
                        <div className="font-medium text-foreground">{p.name} <span className="font-normal text-muted-foreground">· {p.outcome_category_label}</span></div>
                        <div className="mt-0.5">{baselineText(p)} → {targetText(p)}</div>
                        <div className="mt-1 flex flex-wrap gap-1"><BaselineBadge status={p.baseline_status} /><TargetBadge status={p.target_status} /></div>
                      </>}
                    </TableCell>
                    <TableCell className="text-xs">
                      {p && p.actual != null ? <><div className="tabular-nums">{fmtNum(p.actual)} {p.unit}</div><div className="text-muted-foreground">{p.actual_period}</div></>
                        : <span className="text-muted-foreground">No result reported</span>}
                      {p && <div className="mt-1"><ResultBadge status={p.verification_status} /></div>}
                      {i.awaiting_verification > 0 && <div className="mt-1 text-warning">{i.awaiting_verification} awaiting verification</div>}
                    </TableCell>
                    <TableCell className="max-w-48 whitespace-normal text-xs">
                      {p && verifiedText(p) ? <><div className="font-medium text-success tabular-nums">{verifiedText(p)}</div><div className="text-muted-foreground">{p.verified_period}</div></>
                        : <span className="text-muted-foreground">Not verified yet</span>}
                      {i.outcomes_summary.verified > 0 && <div className="mt-1 text-muted-foreground">+ {i.outcomes_summary.verified} verified outcome{i.outcomes_summary.verified > 1 ? "s" : ""} (POC, learning…)</div>}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          </div>
          </>}</Paged>
          <p className="mt-3 text-xs text-muted-foreground">ROI scenario (hours × assumed cost per hour, planned): {inr(t.roi_scenario_planned_annual)} a year. A labelled scenario only, never part of verified results.</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Pipeline by status</CardTitle><CardDescription>{k.ideas} ideas · {k.pending_reviews} department reviews pending</CardDescription></CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          {pipeline.map(([s, n]) => (
            <Link key={s} href={`/ideas?status=${encodeURIComponent(s)}`} className="flex items-center gap-2 rounded-md border px-3 py-2 hover:bg-accent">
              <StatusBadge status={s as IdeaStatus} /><span className="text-lg font-semibold">{n}</span>
            </Link>
          ))}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <ImpactCard title="Verified improvements (all metrics)" desc="Accepted by an independent verifier. Grouped by metric, unit and period; never mixed." rows={data.verified_impact} tone="text-success" />
        <ImpactCard title="Unverified (awaiting verification)" desc="Reported by owners, not yet checked. Excluded from verified totals." rows={data.unverified_impact} tone="text-warning" />
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Verified target attainment (primary metric)</CardTitle>
            <CardDescription>Each initiative&apos;s primary metric only: verified vs planned improvement, 100% = on target. Percentages are not averaged across metrics or initiatives.</CardDescription>
          </CardHeader>
          <CardContent><RealisationChart items={data.initiatives} onSelect={open} /></CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Delivery health</CardTitle></CardHeader>
          <CardContent className="grid gap-5">
            <div className="grid gap-2">
              {(Object.keys(HEALTH) as Health[]).map((h) => (
                <div key={h} className="flex items-center justify-between"><HealthBadge health={h} /><span className="font-semibold">{t.health[h]}</span></div>
              ))}
              <div className="text-xs text-muted-foreground">{t.milestones_done}/{t.milestones_total} milestones done{t.milestones_overdue ? `, ${t.milestones_overdue} overdue` : ""} · {t.awaiting_verification} actuals awaiting verification</div>
            </div>
            <div>
              <h3 className="mb-2 text-sm font-medium">Approved, owner assignment needed</h3>
              {waiting.length ? waiting.map((a) => (
                <div key={a.id} className="flex items-center justify-between gap-3 border-b py-2 last:border-0">
                  <span className="text-sm"><Badge variant="secondary" className="mr-2">{a.id}</Badge>{a.title}</span>
                  <KickoffDialog idea={a} onCreated={open} />
                </div>
              )) : <p className="text-sm text-muted-foreground">Every approved idea has an owner.</p>}
            </div>
          </CardContent>
        </Card>
      </div>

    </div>
  );
}

function ImpactCard({ title, desc, rows, tone }: { title: string; desc: string; rows: ImpactRow[]; tone: string }) {
  return (
    <Card>
      <CardHeader><CardTitle>{title}</CardTitle><CardDescription>{desc}</CardDescription></CardHeader>
      <CardContent>
        {rows.length ? (
          <Table>
            <TableHeader><TableRow><TableHead>Metric</TableHead><TableHead>Period</TableHead><TableHead className="text-right">Improvement</TableHead></TableRow></TableHeader>
            <TableBody>{rows.map((r) => (
              <TableRow key={`${r.metric}-${r.period}`}><TableCell>{r.metric}</TableCell><TableCell className="text-xs">{r.period}</TableCell>
                <TableCell className={`text-right font-medium tabular-nums ${tone}`}>{r.improvement.toLocaleString("en-IN")} {r.unit}</TableCell></TableRow>
            ))}</TableBody>
          </Table>
        ) : <p className="text-sm text-muted-foreground">Nothing yet.</p>}
      </CardContent>
    </Card>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note: React.ReactNode }) {
  return (
    <div className="bg-white/[0.04] p-5">
      <div className="text-sm text-white/70">{label}</div>
      <div className="mt-1 text-[34px] leading-tight font-semibold tabular-nums">{value}</div>
      <div className="mt-1 line-clamp-2 text-xs text-white/60" title={typeof note === "string" ? note : undefined}>{note}</div>
    </div>
  );
}
