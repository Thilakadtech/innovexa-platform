"use client"

import { useEffect, useState } from "react"
import { AlertTriangle, Plus, Trash2, Trophy } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import type { Programme, ProgrammeConfig, ProgrammeList, ProgrammeRules } from "@/lib/innovation"
import type { User } from "@/lib/types"
import { cn } from "@/lib/utils"

const RULES: { key: keyof ProgrammeRules; label: string }[] = [
  { key: "first_in_wins", label: "First in wins: duplicates go to the earliest submission" },
  { key: "new_ideas_only", label: "New ideas only: items already planned or in the backlog don't qualify" },
  { key: "require_backlog_check", label: "The panel records a backlog check before 'Valid'" },
  { key: "require_duplicate_check", label: "The panel records a duplicate check before 'Valid'" },
  { key: "team_split_equal", label: "Team entries split rewards equally among named members" },
  { key: "redistribute_excluded_shares", label: "Give excluded members' shares to the rest of the team" },
  { key: "panel_members_ineligible", label: "Panel members are not eligible for rewards" },
  { key: "panel_decisions_final", label: "Panel decisions on validity and rewards are final" },
  { key: "confidentiality_ack_required", label: "Submitters confirm: no customer data, credentials or production screenshots" },
  { key: "customer_approval_required", label: "Ideas touching customer systems need the customer's approval before a POC" },
]

/** Company administrators configure their innovation programme. Each save is a new version. */
export function ProgrammeSettings() {
  const [list, setList] = useState<ProgrammeList | null>(null)
  const [people, setPeople] = useState<User[]>([])
  const [error, setError] = useState("")
  const load = () => apiFetch<ProgrammeList>("/api/programmes").then(setList).catch((e) => setError(e.message))
  useEffect(() => { load(); apiFetch<User[]>("/api/users").then(setPeople).catch(() => {}) }, [])
  if (!list) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  if (list.enabled === false) return <p className="text-muted-foreground text-sm">Innovation programmes are switched off for this workspace.</p>
  const p = list.programmes[0]
  return p ? <Editor key={`${p.key}-${p.version}`} programme={p} people={people} onSaved={load} />
    : <Start list={list} people={people} onCreated={load} />
}

function PanelPicker({ ids, people, onChange }: { ids: string[]; people: User[]; onChange: (ids: string[]) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {ids.map((id) => (
        <span key={id} className="bg-muted inline-flex items-center gap-1 rounded-full py-1 pr-1 pl-3 text-sm">
          {people.find((u) => u.id === id)?.name ?? id}
          <button type="button" aria-label="Remove" className="hover:bg-background rounded-full p-0.5" onClick={() => onChange(ids.filter((x) => x !== id))}><Trash2 className="size-3.5" /></button>
        </span>
      ))}
      <Select value="" onValueChange={(v) => v && onChange([...ids, v])}>
        <SelectTrigger className="h-8 w-auto text-sm"><SelectValue placeholder="Add panel member" /></SelectTrigger>
        <SelectContent>{people.filter((u) => !ids.includes(u.id)).map((u) => <SelectItem key={u.id} value={u.id}>{u.name} · {u.title || u.department}</SelectItem>)}</SelectContent>
      </Select>
    </div>
  )
}

function Start({ list, people, onCreated }: { list: ProgrammeList; people: User[]; onCreated: () => void }) {
  const [panel, setPanel] = useState<string[]>([])
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const create = async (template: string) => {
    setBusy(true); setError("")
    try { await apiFetch("/api/programmes/from-template", { method: "POST", body: JSON.stringify({ template, panel_member_ids: panel }) }); onCreated() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Trophy className="size-5" /> Start an innovation programme</CardTitle>
        <CardDescription>A programme sets your categories, scoring rubric, validity threshold, fair-play rules, rewards, review panel and decision SLA.
          Ideas submitted while it is open join it. It is your company&apos;s own data; other companies are not affected.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-2"><Label>Review panel</Label><PanelPicker ids={panel} people={people} onChange={setPanel} />
          <p className="text-muted-foreground text-xs">Panel members decide validity and rewards, and are not eligible for rewards themselves.</p></div>
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-2">
        {list.templates.map((t) => (
          <Button key={t.key} onClick={() => create(t.key)} disabled={busy}>Start from: {t.source}</Button>
        ))}
      </CardFooter>
    </Card>
  )
}

function Editor({ programme, people, onSaved }: { programme: Programme; people: User[]; onSaved: () => void }) {
  const [c, setC] = useState<ProgrammeConfig>(programme.config)
  const [status, setStatus] = useState(programme.status)
  const [note, setNote] = useState("")
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [versions, setVersions] = useState<Programme[]>([])
  useEffect(() => { apiFetch<Programme[]>(`/api/programmes/${programme.key}/versions`).then(setVersions).catch(() => {}) }, [programme.key, programme.version])
  const set = <K extends keyof ProgrammeConfig>(k: K, v: ProgrammeConfig[K]) => setC({ ...c, [k]: v })
  const total = Math.round(c.rubric.reduce((s, r) => s + (Number(r.weight) || 0), 0) * 10) / 10
  const voucher = c.rules.monthly_limits[0]
  const save = async () => {
    setBusy(true); setError(""); setMsg("")
    try {
      const p = await apiFetch<Programme>(`/api/programmes/${programme.key}`, { method: "PUT", body: JSON.stringify({ config: c, status, note: note || null }) })
      setMsg(`Saved as version ${p.version}. New ideas, decisions and rewards use it; earlier ones keep their version.`)
      setNote(""); onSaved()
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-6">
      {!c.sla.confirmed && (
        <Alert className="border-amber-200 bg-[#FFF8E6]"><AlertTriangle className="size-4 text-amber-700" />
          <AlertTitle>Decision SLA needs confirmation</AlertTitle><AlertDescription>{c.sla.note || "Confirm the panel's decision target."}</AlertDescription></Alert>
      )}
      <Card>
        <CardHeader><CardTitle className="flex flex-wrap items-center gap-2"><Trophy className="size-5" /> {programme.name}
          <Badge variant={programme.open ? "default" : "outline"}>{programme.open ? "Open for submissions" : status === "draft" ? "Draft" : "Not open"}</Badge>
          <span className="text-muted-foreground text-sm font-normal">version {programme.version}</span></CardTitle>
          {c.source && <CardDescription>Based on: {c.source}</CardDescription>}</CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5"><Label htmlFor="pname">Name</Label><Input id="pname" value={c.name} onChange={(e) => set("name", e.target.value)} /></div>
            <div className="space-y-1.5"><Label>Status</Label>
              <Select value={status} onValueChange={(v) => setStatus(v as Programme["status"])}><SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="active">Active</SelectItem><SelectItem value="draft">Draft</SelectItem><SelectItem value="closed">Closed</SelectItem></SelectContent></Select></div>
          </div>
          <div className="space-y-1.5"><Label htmlFor="pdesc">Description</Label><Textarea id="pdesc" rows={2} value={c.description} onChange={(e) => set("description", e.target.value)} /></div>
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5"><Label htmlFor="from">Active from</Label><Input id="from" type="date" value={c.active_from ?? ""} onChange={(e) => set("active_from", e.target.value || null)} /></div>
            <div className="space-y-1.5"><Label htmlFor="to">Active to</Label><Input id="to" type="date" value={c.active_to ?? ""} onChange={(e) => set("active_to", e.target.value || null)} /></div>
            <label className="flex items-end gap-2 pb-2 text-sm"><Checkbox checked={c.submissions_open} onCheckedChange={(v) => set("submissions_open", !!v)} /> Accepting submissions</label>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Categories</CardTitle><CardDescription>What counts as innovation in this programme.</CardDescription></CardHeader>
        <CardContent className="space-y-2">
          {c.categories.map((cat, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[180px_minmax(0,1fr)_auto]">
              <Input aria-label="Category" value={cat.label} onChange={(e) => set("categories", c.categories.map((x, j) => j === i ? { ...x, label: e.target.value } : x))} />
              <Input aria-label="Description" value={cat.description ?? ""} onChange={(e) => set("categories", c.categories.map((x, j) => j === i ? { ...x, description: e.target.value } : x))} />
              <Button variant="ghost" size="icon" aria-label="Remove category" onClick={() => set("categories", c.categories.filter((_, j) => j !== i))}><Trash2 /></Button>
            </div>
          ))}
          <Button variant="outline" size="sm" onClick={() => set("categories", [...c.categories, { key: "", label: "", description: "" }])}><Plus /> Add category</Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Scoring rubric and validity</CardTitle>
          <CardDescription>Score = Σ rating (1-5) × weight ÷ 5. The panel rates; the AI suggests. Weights must total 100.</CardDescription></CardHeader>
        <CardContent className="space-y-2">
          {c.rubric.map((r, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[180px_90px_minmax(0,1fr)_auto]">
              <Input aria-label="Criterion" value={r.label} onChange={(e) => set("rubric", c.rubric.map((x, j) => j === i ? { ...x, label: e.target.value } : x))} />
              <Input aria-label="Weight" type="number" min={1} max={100} value={r.weight} onChange={(e) => set("rubric", c.rubric.map((x, j) => j === i ? { ...x, weight: Number(e.target.value) } : x))} />
              <Input aria-label="What it means" value={r.description ?? ""} onChange={(e) => set("rubric", c.rubric.map((x, j) => j === i ? { ...x, description: e.target.value } : x))} />
              <Button variant="ghost" size="icon" aria-label="Remove criterion" onClick={() => set("rubric", c.rubric.filter((_, j) => j !== i))}><Trash2 /></Button>
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="outline" size="sm" onClick={() => set("rubric", [...c.rubric, { key: "", label: "", weight: 0, description: "" }])}><Plus /> Add criterion</Button>
            <span className={cn("text-sm tabular-nums", total === 100 ? "text-teal" : "text-destructive")}>Total {total}%</span>
          </div>
          <div className="grid max-w-md gap-2 pt-2 sm:grid-cols-[1fr_100px] sm:items-center">
            <Label htmlFor="thr">Valid idea threshold (out of 100)</Label>
            <Input id="thr" type="number" min={0} max={100} value={c.validity_threshold} onChange={(e) => set("validity_threshold", Number(e.target.value))} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Fair-play rules</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {RULES.map((r) => (
            <label key={r.key} className="flex items-start gap-2 text-sm">
              <Checkbox className="mt-0.5" checked={!!c.rules[r.key]} onCheckedChange={(v) => set("rules", { ...c.rules, [r.key]: !!v })} /> {r.label}
            </label>
          ))}
          <div className="grid gap-4 pt-2 sm:grid-cols-2">
            <div className="space-y-1.5"><Label htmlFor="cust">Customer names that need approval</Label>
              <Input id="cust" value={c.rules.customer_names.join(", ")} onChange={(e) => set("rules", { ...c.rules, customer_names: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })} /></div>
            <div className="space-y-1.5"><Label htmlFor="vl">Idea vouchers per person per month</Label>
              <Input id="vl" type="number" min={0} value={voucher?.limit ?? ""} placeholder="No limit"
                onChange={(e) => set("rules", { ...c.rules, monthly_limits: e.target.value === "" ? [] : [{ group: voucher?.group ?? "idea_voucher", basis: voucher?.basis ?? "submission_month", limit: Number(e.target.value) }] })} />
              <p className="text-muted-foreground text-xs">Counted by the month the idea was submitted.</p></div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Rewards</CardTitle><CardDescription>Leave an amount empty while it is not disclosed; Innovexa never fills one in.</CardDescription></CardHeader>
        <CardContent className="space-y-2">
          {c.rewards.map((r, i) => (
            <div key={r.key || i} className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_140px]">
              <Input aria-label="Stage reached" value={r.stage} onChange={(e) => set("rewards", c.rewards.map((x, j) => j === i ? { ...x, stage: e.target.value } : x))} />
              <Input aria-label="Reward" value={r.label} onChange={(e) => set("rewards", c.rewards.map((x, j) => j === i ? { ...x, label: e.target.value } : x))} />
              <Input aria-label="Amount in rupees" type="number" min={0} placeholder="Not disclosed" value={r.amount_inr ?? ""}
                onChange={(e) => set("rewards", c.rewards.map((x, j) => j === i ? { ...x, amount_inr: e.target.value === "" ? null : Number(e.target.value) } : x))} />
            </div>
          ))}
          <label className="flex items-center gap-2 pt-1 text-sm"><Checkbox checked={c.rewards_stack} onCheckedChange={(v) => set("rewards_stack", !!v)} /> Rewards stack: an idea earns at each stage it reaches</label>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Panel, SLA and showcase</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2"><Label>Review panel</Label><PanelPicker ids={c.panel_member_ids} people={people} onChange={(ids) => set("panel_member_ids", ids)} /></div>
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5"><Label htmlFor="wd">Panel decision within (working days)</Label>
              <Input id="wd" type="number" min={1} max={60} value={c.sla.working_days} onChange={(e) => set("sla", { ...c.sla, working_days: Number(e.target.value) })} /></div>
            <label className="flex items-end gap-2 pb-2 text-sm"><Checkbox checked={c.sla.confirmed} onCheckedChange={(v) => set("sla", { ...c.sla, confirmed: !!v })} /> Confirmed by the product owner</label>
            <div className="space-y-1.5"><Label htmlFor="hol">Holidays (YYYY-MM-DD, comma separated)</Label>
              <Input id="hol" value={c.sla.holidays.join(", ")} onChange={(e) => set("sla", { ...c.sla, holidays: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })} /></div>
          </div>
          <div className="space-y-1.5"><Label htmlFor="slanote">SLA note</Label><Input id="slanote" value={c.sla.note} onChange={(e) => set("sla", { ...c.sla, note: e.target.value })} /></div>
          <div className="space-y-1.5"><Label htmlFor="show">Knowledge-sharing showcase</Label>
            <Input id="show" value={c.showcase?.cadence ?? ""} onChange={(e) => set("showcase", { ...(c.showcase ?? {}), cadence: e.target.value })} placeholder="e.g. Alternate Thursdays" /></div>
        </CardContent>
        <CardFooter className="flex flex-col items-stretch gap-3 sm:flex-row sm:items-center">
          <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="What changed (saved with the version)" className="sm:max-w-sm" />
          <Button onClick={save} disabled={busy || total !== 100}>Save as version {programme.version + 1}</Button>
          {msg && <span className="text-teal text-sm">{msg}</span>}
        </CardFooter>
        {error && <CardContent><Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert></CardContent>}
      </Card>

      {versions.length > 1 && (
        <Card>
          <CardHeader><CardTitle>Version history</CardTitle></CardHeader>
          <CardContent><ul className="space-y-1 text-sm">{versions.map((v) => (
            <li key={v.version}>v{v.version} · {v.status} · {v.created_by}, {fmtDate(v.created_at)}{v.note ? ` · ${v.note}` : ""}</li>
          ))}</ul></CardContent>
        </Card>
      )}
    </div>
  )
}
