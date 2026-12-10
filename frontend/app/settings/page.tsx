"use client"

import { useEffect, useState } from "react"

import { CompanyProfileCard } from "@/components/admin/company-profile"
import { PeopleCard } from "@/components/admin/people"
import { SetupCard } from "@/components/admin/setup"
import { DepartmentsCard } from "@/components/admin/departments"
import { ProblemVisibilityCard } from "@/components/admin/problem-visibility"
import { AiSettings } from "@/components/admin/ai-settings"
import { ScoringCard } from "@/components/admin/scoring"
import { ProgrammeSettings } from "@/components/admin/programme"
import { PageHeader } from "@/components/page-header"
import { useSearchParams } from "next/navigation"
import { fmtDate, inr } from "@/lib/format"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Paged } from "@/components/pagination"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { apiFetch } from "@/lib/api"
import type { HistoryEvent } from "@/lib/types"

interface PolicyView {
  active: { version: number; threshold_inr: number; note: string | null; created_by: string; created_at: string }
  versions: { version: number; threshold_inr: number; note: string | null; created_by: string; created_at: string }[]
  pending_routes: { idea_id: string; status: string; route: string; label: string; policy_version: number; route_outdated?: boolean }[]
  decisions: { idea_id: string; outcome: string; policy_version: number; route: string; actor: string; at: string }[]
}

const SECTIONS: Record<string, { title: string; sub: string; body: () => React.ReactNode }> = {
  setup: { title: "Set up your workspace", sub: "A few steps, one at a time. You can come back to any step before you launch.", body: () => <SetupCard policy={<PolicySettings />} /> },
  people: { title: "People & roles", sub: "Invite people and choose what each person can do.", body: () => <PeopleCard /> },
  company: { title: "Company profile", sub: "What the AI knows about you, and how ideas are scored.", body: () => <div className="space-y-6"><CompanyProfileCard editable /><ScoringCard /><DepartmentsCard /><ProblemVisibilityCard /></div> },
  policy: { title: "Approval policy", sub: "Who decides which ideas. Every change is a new version.", body: () => <PolicySettings /> },
  programme: { title: "Innovation programme", sub: "Categories, scoring rubric, fair-play rules, rewards, panel and decision SLA. Every save is a new version.", body: () => <ProgrammeSettings /> },
  ai: { title: "AI model", sub: "Connect your own model. Keys are encrypted and stay on the server.", body: () => <AiSettings /> },
  audit: { title: "Audit log", sub: "Every change, who made it and when.", body: () => <AuditLog /> },
}

export default function SettingsPage() {
  const tab = useSearchParams().get("tab") ?? "company"
  const s = SECTIONS[tab] ?? SECTIONS.company
  return (
    <div>
      <PageHeader title={s.title} sub={s.sub} />
      {s.body()}
    </div>
  )
}

function PolicySettings() {
  const [view, setView] = useState<PolicyView | null>(null)
  const [threshold, setThreshold] = useState("")
  const [note, setNote] = useState("")
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")
  const load = (v: PolicyView) => { setView(v); setThreshold(String(v.active.threshold_inr)) }
  useEffect(() => { apiFetch<PolicyView>("/api/policy").then(load).catch((e) => setError(e.message)) }, [])

  const save = async () => {
    setMsg("")
    setError("")
    try {
      const v = await apiFetch<PolicyView>("/api/policy", { method: "PUT", body: JSON.stringify({ threshold_inr: Number(threshold), note: note || null }) })
      load(v)
      setNote("")
      setMsg(`Version ${v.active.version} is active.`)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  if (!view) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Approval budget limit</CardTitle>
          <CardDescription>
            Version {view.active.version}. An idea goes to the submitter&apos;s reporting manager, who reviews it and approves, rejects or asks for changes.
            Up to {inr(view.active.threshold_inr)} the manager&apos;s approval is final. Above it, the manager endorses it and leadership approves.
            Once approved, the submitter owns the project and builds the team. People without a manager are picked up by a reviewer, and their department head approves.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-[200px_1fr]">
          <div className="space-y-1.5"><Label htmlFor="thr">Budget limit (INR)</Label>
            <Input id="thr" type="number" min={0} value={threshold} onChange={(e) => setThreshold(e.target.value)} /></div>
          <div className="space-y-1.5"><Label htmlFor="pnote">Change note</Label>
            <Input id="pnote" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Why it changed" /></div>
        </CardContent>
        <CardFooter className="justify-between gap-3">
          <span className="text-sm">{msg && <span className="text-success">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</span>
          <Button onClick={save} disabled={!threshold || Number(threshold) < 0}>Save new version</Button>
        </CardFooter>
      </Card>
      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">Open ideas and their route</CardTitle></CardHeader>
          <CardContent>
            <Table>
              <TableHeader><TableRow><TableHead>Idea</TableHead><TableHead>Status</TableHead><TableHead>Route</TableHead></TableRow></TableHeader>
              <TableBody>{view.pending_routes.map((r) => (
                <TableRow key={r.idea_id}><TableCell className="font-mono text-xs">{r.idea_id}</TableCell><TableCell className="text-xs">{r.status}</TableCell>
                  <TableCell className="text-xs">{r.label} <span className="text-muted-foreground">(v{r.policy_version})</span>{r.route_outdated && <Badge variant="warning" className="ml-1 text-[10px]">re-route needed</Badge>}</TableCell></TableRow>
              ))}</TableBody>
            </Table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-base">Recent decisions</CardTitle></CardHeader>
          <CardContent>
            <Table>
              <TableHeader><TableRow><TableHead>Idea</TableHead><TableHead>Outcome</TableHead><TableHead>Policy</TableHead></TableRow></TableHeader>
              <TableBody>{view.decisions.map((d, i) => (
                <TableRow key={i}><TableCell className="font-mono text-xs">{d.idea_id}</TableCell><TableCell className="text-xs">{d.outcome} by {d.actor}</TableCell>
                  <TableCell className="text-xs">v{d.policy_version} · {d.route}</TableCell></TableRow>
              ))}</TableBody>
            </Table>
            <p className="text-muted-foreground mt-3 text-xs">Versions: {view.versions.map((v) => `v${v.version} ${inr(v.threshold_inr)}`).join(" · ")}</p>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function AuditLog() {
  const [rows, setRows] = useState<HistoryEvent[]>([])
  const [error, setError] = useState("")
  const [q, setQ] = useState("")
  useEffect(() => { apiFetch<HistoryEvent[]>("/api/audit?limit=200").then(setRows).catch((e) => setError(e.message)) }, [])
  if (error) return <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>
  const ql = q.trim().toLowerCase()
  const shown = ql ? rows.filter((r) => `${r.actor} ${r.kind} ${r.to_status ?? ""} ${r.idea_id ?? ""} ${r.note ?? ""}`.toLowerCase().includes(ql)) : rows
  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div><CardTitle>Audit log</CardTitle><CardDescription>Latest 200 events{ql ? ` · ${shown.length} match` : ""}.</CardDescription></div>
        <Input placeholder="Filter by person, event or text" aria-label="Filter the audit log" value={q} onChange={(e) => setQ(e.target.value)} className="sm:w-72" />
      </CardHeader>
      <CardContent>
        {!shown.length && <p className="text-muted-foreground py-8 text-center text-sm">{rows.length ? "No events match." : "No events yet."}</p>}
        {shown.length > 0 && <Paged items={shown} resetKey={ql}>{(page) => <Table>
          <TableHeader><TableRow><TableHead>When</TableHead><TableHead>Who</TableHead><TableHead>Event</TableHead><TableHead>Idea</TableHead><TableHead>Detail</TableHead></TableRow></TableHeader>
          <TableBody>{page.map((r) => (
            <TableRow key={r.id}>
              <TableCell className="text-muted-foreground text-xs whitespace-nowrap">{fmtDate(r.created_at)}</TableCell>
              <TableCell className="text-xs">{r.actor}</TableCell>
              <TableCell className="text-xs">{r.kind.replaceAll("_", " ")}{r.to_status && ` → ${r.to_status}`}</TableCell>
              <TableCell className="font-mono text-xs">{r.idea_id ?? "–"}</TableCell>
              <TableCell className="max-w-sm text-xs whitespace-normal">{r.note}</TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>}</Paged>}
      </CardContent>
    </Card>
  )
}
