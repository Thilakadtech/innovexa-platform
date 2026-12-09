"use client"

import { useEffect, useState } from "react"
import { Plus, Scale, Trash2, Wand2 } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import { cn } from "@/lib/utils"

interface Criterion { key?: string; label: string; weight: number; description?: string | null; custom?: boolean }
interface RubricVersion { version: string; criteria: Criterion[]; created_by?: string; created_at?: string | null; note?: string | null }
interface RubricView { active: RubricVersion; versions: RubricVersion[] }

const BAR = ["#0B1F3B", "#FF621A", "#0FB5A5", "#2563EB", "#B45309", "#526174", "#15803D", "#7C3AED", "#DB2777", "#0891B2", "#65A30D", "#9F1239"]
const round = (n: number) => Math.round(n * 10) / 10

/** Scale every criterion except `fixed` so the total is exactly 100. */
function balance(list: Criterion[], fixed: number): Criterion[] {
  const target = 100 - list[fixed].weight
  const others = list.reduce((s, c, i) => (i === fixed ? s : s + c.weight), 0)
  if (target <= 0 || others <= 0) return list
  const out = list.map((c, i) => (i === fixed ? c : { ...c, weight: Math.max(1, Math.round((c.weight / others) * target)) }))
  const drift = 100 - out.reduce((s, c) => s + c.weight, 0)
  const j = out.findIndex((_, i) => i !== fixed)
  if (j >= 0) out[j] = { ...out[j], weight: out[j].weight + drift }
  return out
}

export function ScoringCard() {
  const [view, setView] = useState<RubricView | null>(null)
  const [rows, setRows] = useState<Criterion[]>([])
  const [adding, setAdding] = useState(false)
  const [note, setNote] = useState("")
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const load = (v: RubricView) => { setView(v); setRows(v.active.criteria.map((c) => ({ ...c }))) }
  useEffect(() => { apiFetch<RubricView>("/api/rubric").then(load).catch((e) => setError(e.message)) }, [])
  if (!view) return <p className="text-muted-foreground text-sm">{error || "Loading scoring criteria…"}</p>

  const total = round(rows.reduce((s, c) => s + (Number(c.weight) || 0), 0))
  const ok = Math.abs(total - 100) < 0.05 && rows.length >= 2 && rows.every((c) => c.label.trim() && c.weight >= 1)
  const dirty = JSON.stringify(rows) !== JSON.stringify(view.active.criteria)
  const set = (i: number, patch: Partial<Criterion>) => setRows(rows.map((c, j) => (j === i ? { ...c, ...patch } : c)))

  const save = async () => {
    setBusy(true)
    setMsg("")
    setError("")
    try {
      const v = await apiFetch<RubricView>("/api/rubric", {
        method: "PUT",
        body: JSON.stringify({ note: note || null, criteria: rows.map((c) => ({ key: c.key || null, label: c.label.trim(), weight: Number(c.weight), description: c.description || null })) }),
      })
      load(v)
      setNote("")
      setMsg(`Saved as ${v.active.version}. New and re-run evaluations use these weights.`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Scale className="text-primary size-5" /> Scoring criteria</CardTitle>
        <CardDescription>Each idea gets 1 to 5 on every criterion. Weights decide how much each counts and must add up to 100%.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex h-3 w-full overflow-hidden rounded-full bg-muted" role="img" aria-label={`Weights: ${rows.map((c) => `${c.label} ${c.weight}%`).join(", ")}`}>
          {rows.map((c, i) => <div key={i} style={{ width: `${Math.min(100, (c.weight / Math.max(total, 100)) * 100)}%`, background: BAR[i % BAR.length] }} />)}
        </div>
        <ul className="divide-y rounded-xl border">
          {rows.map((c, i) => (
            <li key={c.key ?? `new-${i}`} className="grid items-center gap-2 p-3 sm:grid-cols-[12px_1fr_1.4fr_120px_36px]">
              <span className="hidden size-3 rounded-full sm:block" style={{ background: BAR[i % BAR.length] }} aria-hidden />
              <div className="flex items-center gap-2">
                <Input aria-label="Criterion name" value={c.label} onChange={(e) => set(i, { label: e.target.value })} maxLength={60} />
                {!c.custom && c.key && <Badge variant="neutral" className="hidden text-[10px] md:inline-flex">Built-in</Badge>}
              </div>
              <Input aria-label={`What ${c.label} measures`} value={c.description ?? ""} placeholder="What it measures (optional)"
                onChange={(e) => set(i, { description: e.target.value })} maxLength={200} />
              <div className="relative">
                <Input aria-label={`${c.label} weight`} type="number" min={1} max={100} step={1} value={c.weight} className="pr-8 text-right tabular-nums"
                  onChange={(e) => set(i, { weight: Number(e.target.value) })} />
                <span className="text-muted-foreground pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-sm">%</span>
              </div>
              <Button variant="ghost" size="icon" aria-label={`Remove ${c.label}`} disabled={rows.length <= 2}
                onClick={() => setRows(rows.filter((_, j) => j !== i))}><Trash2 /></Button>
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="outline" size="sm" onClick={() => setAdding(true)} disabled={rows.length >= 12}><Plus /> Add criterion</Button>
          <div className="flex items-center gap-3">
            {!ok && total !== 100 && rows.length > 1 && (
              <Button variant="ghost" size="sm" onClick={() => setRows(balance(rows, rows.length - 1))}><Wand2 /> Balance to 100%</Button>
            )}
            <span className={cn("text-sm font-semibold tabular-nums", ok ? "text-success" : "text-warning")} aria-live="polite">
              Total {total}%{!ok && total !== 100 ? ` · ${total > 100 ? "remove" : "add"} ${round(Math.abs(100 - total))}%` : ""}
            </span>
          </div>
        </div>
        <div className="space-y-1.5"><Label htmlFor="rb-note">Change note</Label>
          <Input id="rb-note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Why the weights changed (optional)" /></div>
        <p className="text-muted-foreground text-xs">
          Active: {view.active.version}{view.active.created_by ? ` by ${view.active.created_by}` : ""}{view.active.created_at ? ` on ${fmtDate(view.active.created_at)}` : ""}.
          Past evaluations keep the weights they were scored with. The offline rubric can&apos;t rate new criteria; a connected AI model can.
        </p>
      </CardContent>
      <CardFooter className="justify-between gap-3">
        <span className="text-sm">{msg && <span className="text-success">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</span>
        <Button onClick={save} disabled={!ok || !dirty || busy}>Save new version</Button>
      </CardFooter>
      {adding && <AddCriterion open onClose={() => setAdding(false)} total={total}
        onAdd={(c, rebalance) => {
          const next = [...rows, c]
          setRows(rebalance ? balance(next, next.length - 1) : next)
          setAdding(false)
        }} />}
    </Card>
  )
}

function AddCriterion({ open, onClose, onAdd, total }: { open: boolean; total: number; onClose: () => void; onAdd: (c: Criterion, rebalance: boolean) => void }) {
  const [label, setLabel] = useState("")
  const [description, setDescription] = useState("")
  const [weight, setWeight] = useState("10")
  const [rebalance, setRebalance] = useState(true)
  const w = Number(weight)
  const valid = label.trim().length > 0 && w >= 1 && w <= 90
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form onSubmit={(e) => { e.preventDefault(); if (valid) onAdd({ label: label.trim(), description: description.trim() || null, weight: w, custom: true }, rebalance) }} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Add a scoring criterion</DialogTitle>
            <DialogDescription>Name it and say how much it should count.</DialogDescription>
          </DialogHeader>
          <div className="space-y-1.5"><Label htmlFor="nc-label">Name</Label>
            <Input id="nc-label" autoFocus value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Client value" maxLength={60} required /></div>
          <div className="space-y-1.5"><Label htmlFor="nc-desc">What it measures <span className="text-muted-foreground font-normal">(helps the AI)</span></Label>
            <Input id="nc-desc" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="e.g. Benefit to our clients and renewals" maxLength={200} /></div>
          <div className="space-y-1.5"><Label htmlFor="nc-weight">Weight</Label>
            <div className="relative w-32">
              <Input id="nc-weight" type="number" min={1} max={90} value={weight} onChange={(e) => setWeight(e.target.value)} className="pr-8 text-right" required />
              <span className="text-muted-foreground pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-sm">%</span>
            </div>
          </div>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="accent-[#0B1F3B] mt-1" checked={rebalance} onChange={(e) => setRebalance(e.target.checked)} />
            <span>Reduce the other criteria proportionally so the total stays 100%
              <span className="text-muted-foreground block text-xs">Otherwise the total becomes {round(total + (w || 0))}% and you adjust it yourself.</span></span>
          </label>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={!valid}>Add criterion</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
