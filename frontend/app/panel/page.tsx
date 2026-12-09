"use client"

import Link from "next/link"
import { useEffect, useMemo, useState } from "react"
import { AlertTriangle, CalendarClock, Gift, Search } from "lucide-react"

import { PageHeader } from "@/components/page-header"
import { StatusBadge } from "@/components/status-badge"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { apiFetch } from "@/lib/api"
import { fmtDay, stageLabel, type AiEligibility, type Sla } from "@/lib/innovation"
import type { IdeaStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

interface Row {
  id: string; title: string; department: string; submitter: string; status: IdeaStatus; created_at: string
  maturity_stage: number | null; pathway: string | null; categories: string[]; programme: string
  programme_status: string | null; programme_status_label: string; ai: AiEligibility | null; sla: Sla | null
  customer_approval: string | null; backlog: string | null; duplicate: string | null; conflicted: boolean; rewards: number
}

const TABS: { key: string; label: string; filter: (r: Row) => boolean }[] = [
  { key: "waiting", label: "Waiting for the panel", filter: (r) => !r.programme_status || r.programme_status === "submitted" },
  { key: "overdue", label: "Overdue", filter: (r) => !!r.sla?.overdue },
  { key: "fast", label: "Fast track (existing work)", filter: (r) => r.pathway === "fast_track" },
  { key: "valid", label: "Valid and beyond", filter: (r) => ["valid", "approved_for_poc", "approved_for_pilot", "approved_for_rollout", "poc_validated", "implementation_confirmed", "business_impact_confirmed"].includes(r.programme_status ?? "") },
  { key: "all", label: "All", filter: () => true },
]

/** The programme panel's queue: SLA first, then the AI suggestion (reference only) and the fair-play flags. */
export default function PanelQueue() {
  const [data, setData] = useState<{ items: Row[]; programmes: { name: string; version: number }[] } | null>(null)
  const [error, setError] = useState("")
  const [tab, setTab] = useState("waiting")
  const [q, setQ] = useState("")
  useEffect(() => { apiFetch<{ items: Row[]; programmes: { name: string; version: number }[] }>("/api/programme/queue").then(setData).catch((e) => setError(e.message)) }, [])
  const rows = useMemo(() => (data?.items ?? []).filter(TABS.find((t) => t.key === tab)!.filter)
    .filter((r) => !q || `${r.id} ${r.title} ${r.submitter} ${r.department}`.toLowerCase().includes(q.toLowerCase())), [data, tab, q])
  const overdue = (data?.items ?? []).filter((r) => r.sla?.overdue).length
  return (
    <div className="space-y-6">
      <PageHeader title="Innovation panel" eyebrow={data?.programmes.map((p) => p.name).join(", ")}
        sub={data ? `${(data.items ?? []).filter(TABS[0].filter).length} waiting for a decision${overdue ? `, ${overdue} overdue` : ""}. The panel decides validity and rewards; AI scores are suggestions.` : "Loading…"} />
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="h-auto flex-wrap">
            {TABS.map((t) => <TabsTrigger key={t.key} value={t.key}>{t.label} <span className="text-muted-foreground ml-1 tabular-nums">{(data?.items ?? []).filter(t.filter).length}</span></TabsTrigger>)}
          </TabsList>
        </Tabs>
        <div className="relative sm:w-64"><Search className="text-muted-foreground absolute top-2.5 left-2.5 size-4" /><Input className="pl-8" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search" aria-label="Search" /></div>
      </div>
      <Card className="py-0">
        <Table>
          <TableHeader><TableRow>
            <TableHead>Innovation</TableHead><TableHead>Stage</TableHead><TableHead>Panel</TableHead>
            <TableHead>AI suggestion</TableHead><TableHead>Checks</TableHead><TableHead>Decision due</TableHead>
          </TableRow></TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.id} className={cn(r.sla?.overdue && "bg-red-50/60")}>
                <TableCell className="max-w-80">
                  <Link href={`/ideas/${r.id}?tab=programme`} className="hover:text-navy block truncate font-medium">{r.title}</Link>
                  <div className="text-muted-foreground text-xs"><span className="font-mono">{r.id}</span> · {r.submitter} · {r.department}</div>
                  {r.conflicted && <div className="text-xs text-amber-700">You are on the team: you sit out</div>}
                </TableCell>
                <TableCell className="text-sm">{r.maturity_stage ? `${r.maturity_stage}. ${stageLabel(r.maturity_stage)}` : "Not stated"}
                  {r.pathway === "fast_track" && <Badge variant="outline" className="border-teal text-teal ml-1">Fast track</Badge>}</TableCell>
                <TableCell><Badge variant="secondary">{r.programme_status_label}</Badge> <StatusBadge status={r.status} className="ml-1" />
                  {r.rewards > 0 && <span className="text-teal ml-1 inline-flex items-center gap-0.5 text-xs"><Gift className="size-3" />{r.rewards}</span>}</TableCell>
                <TableCell className="text-sm">{r.ai?.score != null ? <span className={cn("font-semibold tabular-nums", r.ai.state === "meets" ? "text-teal" : "text-amber-700")}>{r.ai.score}</span> : <span className="text-muted-foreground text-xs">{r.ai?.state === "incomplete" ? "Incomplete" : "None yet"}</span>}</TableCell>
                <TableCell className="text-xs">
                  <div>Backlog: {r.backlog ?? "not checked"}</div><div>Duplicate: {r.duplicate ?? "not checked"}</div>
                  {r.customer_approval && <div className={r.customer_approval === "approved" ? "text-teal" : "text-amber-700"}>Customer: {r.customer_approval}</div>}
                </TableCell>
                <TableCell className="text-sm whitespace-nowrap">
                  {r.sla ? (r.sla.decided_on ? <span className="text-muted-foreground">Decided {fmtDay(r.sla.decided_on)}</span>
                    : <span className={cn("inline-flex items-center gap-1", r.sla.overdue && "font-medium text-red-700")}>
                      {r.sla.overdue ? <AlertTriangle className="size-3.5" /> : <CalendarClock className="size-3.5" />}{fmtDay(r.sla.due_on)}</span>) : "-"}
                </TableCell>
              </TableRow>
            ))}
            {!rows.length && <TableRow><TableCell colSpan={6} className="text-muted-foreground py-10 text-center">Nothing here.</TableCell></TableRow>}
          </TableBody>
        </Table>
      </Card>
      {data?.items.some((r) => r.sla && !r.sla.confirmed) && <p className="text-muted-foreground text-xs">The decision SLA is not yet confirmed by the product owner (the rulebook mentions both 7 and 10 working days).</p>}
    </div>
  )
}
