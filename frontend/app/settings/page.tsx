"use client"

import { useEffect, useState } from "react"
import { CheckCircle2, CircleDashed } from "lucide-react"

import { CompanyProfileCard } from "@/components/admin/company-profile"
import { PeopleCard } from "@/components/admin/people"
import { SetupCard } from "@/components/admin/setup"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { fmtDate, inr } from "@/lib/format"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { apiFetch } from "@/lib/api"
import type { HistoryEvent, Meta } from "@/lib/types"

interface PolicyView {
  active: { version: number; threshold_inr: number; note: string | null; created_by: string; created_at: string }
  versions: { version: number; threshold_inr: number; note: string | null; created_by: string; created_at: string }[]
  pending_routes: { idea_id: string; status: string; route: string; label: string; policy_version: number; route_outdated?: boolean }[]
  decisions: { idea_id: string; outcome: string; policy_version: number; route: string; actor: string; at: string }[]
}

export default function SettingsPage() {
  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Admin settings</h1>
        <p className="text-muted-foreground text-sm">Setup, people and roles, company context, approval policy, AI model and the audit trail. Every change is versioned and logged.</p>
      </div>
      <Tabs defaultValue="setup">
        <TabsList>
          <TabsTrigger value="setup">Setup</TabsTrigger>
          <TabsTrigger value="people">People</TabsTrigger>
          <TabsTrigger value="company">Company profile</TabsTrigger>
          <TabsTrigger value="policy">Approval policy</TabsTrigger>
          <TabsTrigger value="ai">AI model</TabsTrigger>
          <TabsTrigger value="audit">Audit log</TabsTrigger>
        </TabsList>
        <TabsContent value="setup" className="mt-4"><SetupCard /></TabsContent>
        <TabsContent value="people" className="mt-4"><PeopleCard /></TabsContent>
        <TabsContent value="company" className="mt-4"><CompanyProfileCard editable /></TabsContent>
        <TabsContent value="policy" className="mt-4"><PolicySettings /></TabsContent>
        <TabsContent value="ai" className="mt-4"><AiSettings /></TabsContent>
        <TabsContent value="audit" className="mt-4"><AuditLog /></TabsContent>
      </Tabs>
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
      setMsg(`Policy v${v.active.version} is active. Ideas not yet routed follow it. Routed ideas keep their route until a reviewer re-routes them; past decisions keep their version.`)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  if (!view) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Approval threshold</CardTitle>
          <CardDescription>
            Policy v{view.active.version}: investment above {inr(view.active.threshold_inr)} goes to leadership. High risk or
            sensitive ideas always need a specialist review and leadership; several departments or company-wide reach goes to
            leadership; otherwise the department head decides.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-[200px_1fr]">
          <div className="space-y-1.5"><Label htmlFor="thr">Threshold (INR)</Label>
            <Input id="thr" type="number" min={0} value={threshold} onChange={(e) => setThreshold(e.target.value)} /></div>
          <div className="space-y-1.5"><Label htmlFor="pnote">Change note</Label>
            <Input id="pnote" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Why it changed" /></div>
        </CardContent>
        <CardFooter className="justify-between gap-3">
          <span className="text-sm">{msg && <span className="text-emerald-700">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</span>
          <Button onClick={save} disabled={!threshold || Number(threshold) < 0}>Save new version</Button>
        </CardFooter>
      </Card>
      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">Pending ideas and their current route</CardTitle></CardHeader>
          <CardContent>
            <Table>
              <TableHeader><TableRow><TableHead>Idea</TableHead><TableHead>Status</TableHead><TableHead>Route</TableHead></TableRow></TableHeader>
              <TableBody>{view.pending_routes.map((r) => (
                <TableRow key={r.idea_id}><TableCell className="font-mono text-xs">{r.idea_id}</TableCell><TableCell className="text-xs">{r.status}</TableCell>
                  <TableCell className="text-xs">{r.label} <span className="text-muted-foreground">(v{r.policy_version})</span>{r.route_outdated && <Badge variant="outline" className="ml-1 border-amber-200 bg-amber-50 text-[10px] text-amber-800">re-route needed</Badge>}</TableCell></TableRow>
              ))}</TableBody>
            </Table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-base">Decisions (keep the policy they were made under)</CardTitle></CardHeader>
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
  useEffect(() => { apiFetch<HistoryEvent[]>("/api/audit?limit=200").then(setRows).catch((e) => setError(e.message)) }, [])
  if (error) return <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>
  return (
    <Card>
      <CardHeader><CardTitle>Audit log</CardTitle><CardDescription>Most recent 200 events. Sensitive ideas you are not authorised for are left out.</CardDescription></CardHeader>
      <CardContent>
        <Table>
          <TableHeader><TableRow><TableHead>When</TableHead><TableHead>Who</TableHead><TableHead>Event</TableHead><TableHead>Idea</TableHead><TableHead>Detail</TableHead></TableRow></TableHeader>
          <TableBody>{rows.map((r) => (
            <TableRow key={r.id}>
              <TableCell className="text-muted-foreground text-xs whitespace-nowrap">{fmtDate(r.created_at)}</TableCell>
              <TableCell className="text-xs">{r.actor}</TableCell>
              <TableCell className="text-xs">{r.kind.replaceAll("_", " ")}{r.to_status && ` → ${r.to_status}`}</TableCell>
              <TableCell className="font-mono text-xs">{r.idea_id ?? "–"}</TableCell>
              <TableCell className="max-w-sm text-xs whitespace-normal">{r.note}</TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}

function AiSettings() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [provider, setProvider] = useState("auto")
  const [model, setModel] = useState("")
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")

  useEffect(() => {
    apiFetch<Meta>("/api/meta").then((m) => {
      setMeta(m)
      setProvider(m.ai.default_provider === "none" ? "offline" : m.ai.default_provider)
      setModel(m.ai.default_model ?? "")
    }).catch((e) => setError(e.message))
  }, [])

  const save = async () => {
    setMsg("")
    setError("")
    try {
      const m = await apiFetch<Meta>("/api/ai/settings", { method: "PUT", body: JSON.stringify({ provider, model: model || null }) })
      setMeta(m)
      setMsg(`Saved. New evaluations use ${m.ai.resolved_provider}.`)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const p = meta?.ai.providers.find((x) => x.name === provider)

  return (
    <div className="space-y-6">
      <p className="text-muted-foreground text-sm">Innovexa is model-agnostic: every provider gets the same prompt (with the company profile) and must return the same structured assessment.</p>
      <Card>
        <CardHeader>
          <CardTitle>Default evaluation model</CardTitle>
          <CardDescription>Used for new submissions and revisions. Managers can still pick a different model per run on any idea.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label>Provider</Label>
            <Select value={provider} onValueChange={(v) => { setProvider(v); setModel("") }}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="auto">Auto (first configured, else offline)</SelectItem>
                {meta?.ai.providers.map((x) => <SelectItem key={x.name} value={x.name}>{x.label}{!x.configured && " (not configured)"}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          {p && p.name !== "offline" && (
            <div className="space-y-1.5">
              <Label htmlFor="model">Model</Label>
              <Input id="model" list="settings-models" value={model} onChange={(e) => setModel(e.target.value)} placeholder={p.default_model || "model id"} />
              <datalist id="settings-models">{p.suggested_models.map((m) => <option key={m} value={m} />)}</datalist>
            </div>
          )}
        </CardContent>
        <CardFooter className="justify-between gap-3">
          <span className="text-sm">{msg && <span className="text-emerald-700">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</span>
          <Button onClick={save}>Save</Button>
        </CardFooter>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Providers</CardTitle>
          <CardDescription>API keys are read from <code>backend/.env</code> on the server, never entered in the browser.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader><TableRow><TableHead>Provider</TableHead><TableHead>Status</TableHead><TableHead>Key variable</TableHead><TableHead>Default model</TableHead></TableRow></TableHeader>
            <TableBody>
              {meta?.ai.providers.map((x) => (
                <TableRow key={x.name}>
                  <TableCell className="font-medium">{x.label}</TableCell>
                  <TableCell>{x.configured
                    ? <Badge variant="outline" className="border-emerald-200 text-emerald-700"><CheckCircle2 /> Ready</Badge>
                    : <Badge variant="outline" className="text-muted-foreground"><CircleDashed /> No key</Badge>}</TableCell>
                  <TableCell className="font-mono text-xs">{x.key_env ?? "–"}</TableCell>
                  <TableCell className="font-mono text-xs">{x.default_model || "set OPENAI_MODEL"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Alert className="mt-4"><AlertDescription>If a live provider fails (bad key, quota, network), Innovexa falls back to the offline rubric and labels the result, so a demo never breaks.</AlertDescription></Alert>
        </CardContent>
      </Card>
    </div>
  )
}
