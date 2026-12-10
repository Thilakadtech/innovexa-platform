"use client";
// Company-wide impact summary: achievement stages and verified outcomes per category, never one blended number.
import Link from "next/link";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fmtNum, type ImpactSummary } from "@/lib/delivery";

export function ImpactSummaryCard({ s }: { s: ImpactSummary }) {
  const withResults = s.categories.filter((c) => c.verified.length || c.outcomes.length);
  const empty = s.categories.filter((c) => !c.verified.length && !c.outcomes.length).map((c) => c.label);
  return (
    <Card>
      <CardHeader>
        <CardTitle>What initiatives have delivered</CardTitle>
        <CardDescription>{s.basis}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-5">
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-4 lg:grid-cols-8">
          <Tile label="Total initiatives" value={s.initiatives} />
          {s.achievement_reached.map((a) => <Tile key={a.stage} label={a.label} value={a.initiatives} note="reached, confirmed" />)}
          <Tile label="With verified results" value={s.initiatives_with_verified_results} />
          <Tile label="Awaiting verification" value={s.awaiting_verification} note={s.evidence_requested ? `${s.evidence_requested} evidence requested` : "results and outcomes"} warn={s.awaiting_verification > 0} />
        </div>
        {s.no_stage_confirmed > 0 && (
          <p className="-mt-2 text-xs text-muted-foreground">{s.no_stage_confirmed} initiative{s.no_stage_confirmed > 1 ? "s have" : " has"} no achievement stage confirmed yet. Stages advance only when an independent reviewer verifies the evidence.</p>
        )}
        {withResults.length ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {withResults.map((c) => (
              <section key={c.category} className="rounded-xl border p-4" aria-label={`${c.label} outcomes`}>
                <h3 className="text-sm font-semibold">{c.label} <span className="font-normal text-muted-foreground">· {c.initiatives} initiative{c.initiatives === 1 ? "" : "s"}</span></h3>
                {c.verified.length > 0 && (
                  <ul className="mt-2 space-y-1 text-sm">
                    {c.verified.map((v, n) => (
                      <li key={n} className="flex items-baseline justify-between gap-3">
                        <span>{v.metric} <span className="text-xs text-muted-foreground">({v.period}{v.basis === "result" ? ", result only: no usable baseline" : ""})</span></span>
                        <span className="shrink-0 font-medium tabular-nums text-success">{v.basis === "improvement" && v.value > 0 ? "+" : ""}{fmtNum(v.value)} {v.unit}{v.basis === "improvement" ? " improvement" : ""}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {c.outcomes.length > 0 && (
                  <ul className="mt-2 space-y-1 text-sm">
                    {c.outcomes.map((o, n) => (
                      <li key={n}><Link href={`/delivery/${o.initiative_id}`} className="hover:underline">{o.title}</Link>
                        {o.stage && <span className="ml-1 text-xs text-muted-foreground">· {o.stage}</span>}</li>
                    ))}
                  </ul>
                )}
              </section>
            ))}
          </div>
        ) : <p className="text-sm text-muted-foreground">No verified results or outcomes yet. Reported results appear here once an independent verifier accepts them.</p>}
        {empty.length > 0 && <p className="text-xs text-muted-foreground">Nothing verified yet for: {empty.join(", ")}.</p>}
      </CardContent>
    </Card>
  );
}

function Tile({ label, value, note, warn }: { label: string; value: number; note?: string; warn?: boolean }) {
  return (
    <div className="bg-card p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={`mt-0.5 text-2xl font-semibold tabular-nums ${warn ? "text-warning" : ""}`}>{value}</div>
      {note && <div className="text-[11px] text-muted-foreground">{note}</div>}
    </div>
  );
}
