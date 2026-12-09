"use client"

import { BadgeCheck, Gauge, Lightbulb, Ruler, Sparkles, TrendingUp } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { BASIS_LABELS, fmtDay, type ValueView } from "@/lib/innovation"
import { cn } from "@/lib/utils"

const fmt = (n: number | null | undefined) => (n == null ? "–" : n.toLocaleString("en-IN", { maximumFractionDigits: 2 }))

/** The core question of every idea: what value does it bring to the company? Expected, measured and verified
 *  value are shown side by side and never added together. */
export function ValueCard({ value, pending }: { value?: ValueView; pending?: boolean }) {
  if (!value) return null
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5 sm:px-6">
        <CardTitle className="flex flex-wrap items-center gap-2 text-base"><TrendingUp className="size-4" /> Value to the company
          {value.realisation_label && <Badge variant="outline">{value.realisation_label}</Badge>}
        </CardTitle>
        <CardDescription>
          {value.summary ?? (pending ? "The AI is reading what value this brings…" : "Not assessed yet. Re-run the AI assessment to see the value reading.")}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 px-5 sm:px-6 md:grid-cols-3">
        <section className="space-y-2 rounded-xl border p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold"><Lightbulb className="size-4" aria-hidden /> Expected</h3>
          <p className="text-muted-foreground text-xs">What the employee claims and the AI reads from it. Potential, not proven.</p>
          {value.items.length ? (
            <ul className="space-y-2">{value.items.map((i, n) => (
              <li key={n} className="text-sm">
                <span className="font-medium">{i.label}</span>
                <span className="text-muted-foreground block text-xs">{i.description}</span>
                <span className="text-muted-foreground text-[11px]">{BASIS_LABELS[i.basis] ?? i.basis}{i.who_benefits ? ` · for ${i.who_benefits}` : ""}</span>
              </li>
            ))}</ul>
          ) : value.claimed.length ? null : <p className="text-muted-foreground text-sm">No value stated yet.</p>}
          {value.claimed.filter((c) => c.label !== "Expected impact" || !value.items.length).map((c) => (
            <div key={c.label} className="text-sm"><span className="font-medium">{c.label}:</span> {c.text}</div>
          ))}
          {value.scale && value.scale !== "unknown" && <p className="text-muted-foreground flex items-center gap-1 text-xs"><Gauge className="size-3.5" /> Scale: {value.scale}</p>}
        </section>
        <section className="space-y-2 rounded-xl border p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold"><Ruler className="size-4" aria-hidden /> Measured</h3>
          <p className="text-muted-foreground text-xs">Results reported once it is in delivery. Not yet checked.</p>
          {value.measured.length ? (
            <ul className="space-y-2">{value.measured.map((m, n) => (
              <li key={n} className="text-sm"><span className="font-medium">{m.metric}</span>: {fmt(m.value)} {m.unit}
                <span className="text-muted-foreground block text-xs">baseline {fmt(m.baseline)} · target {fmt(m.target)} · {m.period || fmtDay(m.on)}</span></li>
            ))}</ul>
          ) : <p className="text-muted-foreground text-sm">Nothing measured yet.</p>}
        </section>
        <section className={cn("space-y-2 rounded-xl border p-4", value.verified.length && "border-teal/50 bg-[#E6F8F6]")}>
          <h3 className="flex items-center gap-2 text-sm font-semibold"><BadgeCheck className="size-4" aria-hidden /> Verified</h3>
          <p className="text-muted-foreground text-xs">Checked by an authorised person. Only this counts as delivered value.</p>
          {value.verified.length ? (
            <ul className="space-y-2">{value.verified.map((m, n) => (
              <li key={n} className="text-sm"><span className="font-medium">{m.metric}</span>: {fmt(m.value)} {m.unit}
                <span className="text-muted-foreground block text-xs">verified by {m.verified_by} · {m.period || fmtDay(m.on)}</span></li>
            ))}</ul>
          ) : <p className="text-muted-foreground text-sm">No verified results yet.</p>}
        </section>
        {value.evidence_needed.length > 0 && (
          <div className="text-sm md:col-span-3">
            <span className="flex items-center gap-1.5 font-medium"><Sparkles className="size-4" aria-hidden /> What would show the value is real</span>
            <ul className="text-muted-foreground mt-1 list-disc pl-5">{value.evidence_needed.map((e) => <li key={e}>{e}</li>)}</ul>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
