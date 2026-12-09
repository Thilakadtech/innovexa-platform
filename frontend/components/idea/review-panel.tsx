"use client"

import { useEffect, useState } from "react"
import { AlertTriangle, CheckCircle2, Clock, Route as RouteIcon, Users } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import { RECOMMENDATION_LABELS, fmtDate, inr } from "@/lib/format"
import type { IdeaDetail, Meta, Review } from "@/lib/types"
import { cn } from "@/lib/utils"

/** D-03: a routed idea keeps its route when the policy changes, until a reviewer re-routes it with a reason. */
function RerouteNotice({ detail, onChanged }: { detail: IdeaDetail; onChanged: (d: IdeaDetail) => void }) {
  const r = detail.route!
  const [reason, setReason] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  return (
    <Alert className="border-amber-200 bg-amber-50">
      <AlertTriangle />
      <AlertTitle>Routed under policy v{r.policy_version}; v{r.active_policy_version} is now active</AlertTitle>
      <AlertDescription className="space-y-2">
        <p>This route still applies. A reviewer can move it to the current policy.</p>
        {detail.can_route && (
          <div className="flex flex-wrap gap-2">
            <Input className="h-8 max-w-sm bg-white" placeholder="Reason for re-routing" value={reason}
              onChange={(e) => setReason(e.target.value)} />
            <Button size="sm" disabled={busy || reason.trim().length < 3} onClick={async () => {
              setBusy(true); setError("")
              try {
                onChanged(await apiFetch<IdeaDetail>(`/api/ideas/${detail.idea.id}/reroute`, {
                  method: "POST", body: JSON.stringify({ reason }) }))
              } catch (e) { setError(e instanceof Error ? e.message : "Re-route failed") }
              finally { setBusy(false) }
            }}>Re-route to v{r.active_policy_version}</Button>
          </div>
        )}
        {error && <p className="text-destructive text-xs">{error}</p>}
      </AlertDescription>
    </Alert>
  )
}

/** Approval route under the policy version it was confirmed under, plus what still blocks a decision. */
export function RouteCard({ detail, onChanged }: { detail: IdeaDetail; onChanged: (d: IdeaDetail) => void }) {
  const r = detail.route
  if (!r) return null
  const i = detail.idea
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><RouteIcon className="size-5" /> Approval route</CardTitle>
        <CardDescription>Policy v{r.policy_version} · {detail.manager ? `${detail.manager.name} (reporting manager)` : "the manager"} approves up to {inr(r.threshold_inr)}; above that, leadership</CardDescription>
        {detail.can_route && <CardAction><RoutingDialog detail={detail} onChanged={onChanged} /></CardAction>}
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="flex items-center gap-2">
          <Badge className={cn(r.route === "hold" ? "bg-amber-100 text-amber-900" : r.route === "leadership" ? "bg-orange-100 text-orange-900" : "border-green-200 bg-green-50 text-green-800")}>{r.label}</Badge>
          {r.sme_required && <Badge variant="outline">SME review required</Badge>}
          {r.sme_recommended && !r.sme_required && <Badge variant="outline">Specialist consult recommended</Badge>}
        </div>
        <ul className="text-muted-foreground list-disc space-y-1 pl-5 text-xs">{r.reasons.map((x) => <li key={x}>{x}</li>)}</ul>
        {r.route_outdated && <RerouteNotice detail={detail} onChanged={onChanged} />}
        {i.participating_departments?.length ? (
          <dl className="grid grid-cols-[110px_1fr] gap-y-1 text-xs">
            <dt className="text-muted-foreground">Departments</dt><dd>{i.participating_departments.join(", ")}{i.company_wide ? " (company-wide)" : ""}</dd>
            <dt className="text-muted-foreground">Investment</dt><dd>{i.investment_inr == null ? "not confirmed" : inr(i.investment_inr)}</dd>
            <dt className="text-muted-foreground">Risk</dt><dd className="capitalize">{i.risk_level ?? "not confirmed"}</dd>
            <dt className="text-muted-foreground">Sensitive data</dt><dd>{i.sensitive_data == null ? "not confirmed" : i.sensitive_data ? "yes" : "no"}</dd>
            <dt className="text-muted-foreground">Confirmed by</dt><dd>{i.routing_confirmed_by ?? "–"}</dd>
          </dl>
        ) : <p className="text-muted-foreground text-xs">{detail.manager ? `${detail.manager.name} confirms` : "A reviewer confirms"} the departments, cost and risk when triaging.</p>}
        {detail.readiness && !detail.readiness.ready && (
          <Alert className="border-amber-200 bg-amber-50 py-2"><AlertTriangle /><AlertTitle className="text-xs">Before a decision</AlertTitle>
            <AlertDescription className="text-xs"><ul className="list-disc pl-4">{detail.readiness.blockers.map((b) => <li key={b}>{b}</li>)}</ul></AlertDescription></Alert>
        )}
        {detail.readiness?.ready && <p className="flex items-center gap-1 text-xs text-success"><CheckCircle2 className="size-3.5" /> {r.route === "manager" ? `Ready for ${detail.manager?.name ?? "the manager"} to decide.` : r.route === "leadership" ? "Ready to send to leadership." : "All required reviews are in. A reviewer can send it for decision."}</p>}
      </CardContent>
    </Card>
  )
}

const AREAS = ["security", "financial", "technical", "operational"] as const

function RoutingDialog({ detail, onChanged }: { detail: IdeaDetail; onChanged: (d: IdeaDetail) => void }) {
  const i = detail.idea
  const suggested = detail.evaluation?.report?.suggested_departments.map((d) => d.department) ?? [i.department]
  const [open, setOpen] = useState(false)
  const [meta, setMeta] = useState<Meta | null>(null)
  const [depts, setDepts] = useState<string[]>(i.participating_departments ?? suggested)
  const [companyWide, setCompanyWide] = useState(!!i.company_wide)
  const [investment, setInvestment] = useState(i.investment_inr?.toString() ?? "")
  const [risk, setRisk] = useState<string>(i.risk_level ?? "")
  const [sensitive, setSensitive] = useState<string>(i.sensitive_data == null ? "" : i.sensitive_data ? "yes" : "no")
  const [areas, setAreas] = useState<string[]>(detail.reviews.filter((r) => r.kind === "sme").map((r) => r.sme_area ?? ""))
  const hasManager = !!i.manager_id
  const [consults, setConsults] = useState<string[]>(detail.reviews.filter((r) => r.kind === "department").map((r) => r.department))
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  useEffect(() => { if (open && !meta) apiFetch<Meta>("/api/meta").then(setMeta).catch(() => {}) }, [open, meta])
  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v])

  const save = async (start: boolean) => {
    setBusy(true)
    setError("")
    try {
      let d = await apiFetch<IdeaDetail>(`/api/ideas/${i.id}/routing`, {
        method: "POST", body: JSON.stringify({
          departments: depts, company_wide: companyWide, sme_areas: areas.filter(Boolean),
          consult_departments: consults.filter((c) => depts.includes(c)),
          investment_inr: investment === "" ? null : Number(investment), risk_level: risk || null,
          sensitive_data: sensitive === "" ? null : sensitive === "yes", note: note || null,
        }),
      })
      if (start) d = await apiFetch<IdeaDetail>(`/api/ideas/${i.id}/transition`, { method: "POST", body: JSON.stringify({ to_status: "Under Review" }) })
      setOpen(false)
      onChanged(d)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button size="sm" variant={i.status === "Submitted" ? "default" : "outline"}>{i.status === "Submitted" ? "Triage" : "Edit routing"}</Button></DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Confirm routing for {i.id}</DialogTitle>
          <DialogDescription>{hasManager
            ? "You decide this idea. Within the budget limit your approval is final; above it, leadership approves. Consults are optional."
            : "You choose who reviews. Cost decides whether a department head or leadership approves."}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4 text-sm">
          <div className="space-y-2">
            <Label>{hasManager ? "Departments involved" : "Participating departments (each reviews independently)"}</Label>
            <div className="grid grid-cols-3 gap-1.5">
              {(meta?.departments ?? suggested).map((d) => (
                <label key={d} className="flex items-center gap-1.5 text-xs">
                  <Checkbox checked={depts.includes(d)} onCheckedChange={() => setDepts(toggle(depts, d))} />
                  {d}{suggested.includes(d) && <span className="text-primary">•AI</span>}
                </label>
              ))}
            </div>
            <label className="flex items-center gap-1.5 text-xs"><Checkbox checked={companyWide} onCheckedChange={(c) => setCompanyWide(!!c)} /> Company-wide reach</label>
          </div>
          {hasManager && depts.length > 0 && (
            <div className="space-y-2">
              <Label>Ask a department for a consult (optional)</Label>
              <div className="flex flex-wrap gap-3">
                {depts.map((d) => (
                  <label key={d} className="flex items-center gap-1.5 text-xs"><Checkbox checked={consults.includes(d)} onCheckedChange={() => setConsults(toggle(consults, d))} /> {d}</label>
                ))}
              </div>
              <p className="text-muted-foreground text-xs">A reviewer from that department adds a recommendation before you decide.</p>
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="inv">Investment (INR)</Label>
              <Input id="inv" type="number" min={0} value={investment} onChange={(e) => setInvestment(e.target.value)} placeholder="0 is valid" />
            </div>
            <div className="space-y-1.5">
              <Label>Risk</Label>
              <Select value={risk} onValueChange={setRisk}>
                <SelectTrigger className="w-full"><SelectValue placeholder="Not confirmed" /></SelectTrigger>
                <SelectContent><SelectItem value="low">Low</SelectItem><SelectItem value="medium">Medium</SelectItem><SelectItem value="high">High</SelectItem></SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Security / privacy sensitive</Label>
              <Select value={sensitive} onValueChange={setSensitive}>
                <SelectTrigger className="w-full"><SelectValue placeholder="Not confirmed" /></SelectTrigger>
                <SelectContent><SelectItem value="no">No</SelectItem><SelectItem value="yes">Yes</SelectItem></SelectContent>
              </Select>
            </div>
          </div>
          <div className="space-y-2">
            <Label>Specialist consults (optional)</Label>
            <div className="flex flex-wrap gap-3">
              {AREAS.map((a) => (
                <label key={a} className="flex items-center gap-1.5 text-xs capitalize"><Checkbox checked={areas.includes(a)} onCheckedChange={() => setAreas(toggle(areas, a))} /> {a}</label>
              ))}
            </div>
            <p className="text-muted-foreground text-xs">Recommended for high risk or sensitive ideas. Once added, their review must be in before the decision.</p>
          </div>
          <div className="space-y-1.5"><Label htmlFor="rnote">Note (optional)</Label><Input id="rnote" value={note} onChange={(e) => setNote(e.target.value)} /></div>
          {error && <p className="text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="outline" disabled={busy || !depts.length} onClick={() => save(false)}>Save</Button>
          {i.status === "Submitted" && <Button disabled={busy || !depts.length} onClick={() => save(true)}>Save &amp; start review</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Independent reviews per department / specialist on the same idea (no duplicate records). */
export function ReviewsCard({ detail, onChanged }: { detail: IdeaDetail; onChanged: (d: IdeaDetail) => void }) {
  if (!detail.reviews.length && !detail.decisions.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Users className="size-5" /> Reviews &amp; decisions</CardTitle>
        <CardDescription>Consults record their recommendation; the decision shows who made it and why.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {detail.reviews.map((r) => <ReviewRow key={r.id} r={r} ideaId={detail.idea.id} onChanged={onChanged} />)}
        {detail.decisions.map((d) => (
          <div key={d.id} className="bg-accent/40 rounded-lg border p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <Badge>{d.outcome}</Badge>
              <span className="font-medium">{d.actor_name}</span>
              <span className="text-muted-foreground text-xs">{fmtDate(d.created_at)} · policy v{d.policy_version} · {d.route === "leadership" ? "leadership" : d.route === "manager" ? "reporting manager" : "department head"} route{d.ai_score != null ? ` · AI score at the time ${d.ai_score}` : ""}</span>
            </div>
            <p className="mt-1">{d.reason}</p>
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

function ReviewRow({ r, ideaId, onChanged }: { r: Review; ideaId: string; onChanged: (d: IdeaDetail) => void }) {
  const [rec, setRec] = useState<string>(r.recommendation ?? "")
  const [comments, setComments] = useState("")
  const [blocking, setBlocking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const name = r.kind === "sme" ? `${r.sme_area} specialist (SME)` : `${r.department} review`
  const submit = async () => {
    setBusy(true)
    setError("")
    try {
      onChanged(await apiFetch<IdeaDetail>(`/api/ideas/${ideaId}/reviews/${r.id}`, {
        method: "POST", body: JSON.stringify({ recommendation: rec, comments, blocking }),
      }))
      setComments("")
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="rounded-lg border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium capitalize">{name}</span>
        {r.stale ? <Badge variant="outline" className="border-amber-300 text-amber-800">Stale: re-confirm</Badge>
          : r.status === "submitted" ? <Badge variant="outline" className="border-green-200 text-success">{RECOMMENDATION_LABELS[r.recommendation ?? ""]}</Badge>
          : <Badge variant="outline"><Clock className="size-3" /> Pending</Badge>}
        {r.blocking && <Badge variant="destructive">Blocking concern</Badge>}
        {r.reviewer_name && <span className="text-muted-foreground text-xs">{r.reviewer_name}{r.submitted_at ? ` · ${fmtDate(r.submitted_at)}` : ""}{r.reviewed_revision ? ` · rev ${r.reviewed_revision}` : ""}</span>}
      </div>
      {r.comments && <p className="text-muted-foreground mt-1">{r.comments}</p>}
      {r.can_submit && (
        <div className="mt-3 space-y-2 border-t pt-3">
          <div className="flex flex-wrap gap-2">
            <Select value={rec} onValueChange={setRec}>
              <SelectTrigger className="w-56"><SelectValue placeholder="Your recommendation" /></SelectTrigger>
              <SelectContent>{Object.entries(RECOMMENDATION_LABELS).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
            </Select>
            <label className="flex items-center gap-1.5 text-xs"><Checkbox checked={blocking} onCheckedChange={(c) => setBlocking(!!c)} /> Blocking concern</label>
          </div>
          <Textarea rows={2} value={comments} onChange={(e) => setComments(e.target.value)} placeholder="Findings, conditions or questions for this department" />
          <div className="flex items-center justify-end gap-2">
            {error && <span className="text-destructive text-xs">{error}</span>}
            <Button size="sm" disabled={busy || !rec || comments.trim().length < 3} onClick={submit}>{r.status === "pending" ? "Submit review" : "Re-confirm review"}</Button>
          </div>
        </div>
      )}
    </div>
  )
}
