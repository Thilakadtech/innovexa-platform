"use client"

import { useEffect, useState } from "react"
import { Building2, Plus, Trash2 } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import type { CompanyProfile, CompanyProfileView } from "@/lib/types"

/** The company context every AI assessment is judged against. Read-only for everyone; admins edit (new version). */
export function CompanyProfileCard({ editable = false }: { editable?: boolean }) {
  const [view, setView] = useState<CompanyProfileView | null>(null)
  const [draft, setDraft] = useState<CompanyProfile | null>(null)
  const [domains, setDomains] = useState("")
  const [note, setNote] = useState("")
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const load = (v: CompanyProfileView) => {
    setView(v)
    const d = structuredClone(v.active)
    if (d.industry === "Not set yet") { d.industry = ""; d.about = "" } // empty template: show placeholders, not filler
    setDraft(d)
    setDomains((v.active.domains ?? []).join(", "))
  }
  useEffect(() => {
    apiFetch<CompanyProfileView>("/api/company-profile").then(load).catch((e) => setError(e.message))
  }, [])

  if (!view || !draft) return <p className="text-muted-foreground text-sm">{error || "Loading company profile…"}</p>
  const p = view.active
  const set = <K extends keyof CompanyProfile>(k: K, v: CompanyProfile[K]) => setDraft({ ...draft, [k]: v })

  const save = async () => {
    setBusy(true)
    setMsg("")
    setError("")
    try {
      const body = {
        ...draft, note: note || null,
        domains: domains.split(",").map((d) => d.trim()).filter(Boolean),
        products_services: draft.products_services.filter((x) => x.name.trim()),
        strategic_priorities: draft.strategic_priorities.filter((x) => x.label.trim()).map((x) => ({ ...x, id: x.id || null })),
      }
      const v = await apiFetch<CompanyProfileView>("/api/company-profile", { method: "PUT", body: JSON.stringify(body) })
      load(v)
      setNote("")
      setMsg(`Saved as version ${v.active.version}.`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!editable) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Building2 className="text-primary size-5" /> {p.name}</CardTitle>
          <CardDescription>{p.industry} · version {p.version}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5 text-sm">
          <p>{p.about}</p>
          <div className="flex flex-wrap gap-1.5">{p.domains.map((d) => <Badge key={d} variant="secondary">{d}</Badge>)}</div>
          <div>
            <h4 className="mb-1 font-semibold">Products and services</h4>
            <ul className="space-y-1">{p.products_services.map((x) => <li key={x.name}><span className="font-medium">{x.name}</span> <span className="text-muted-foreground">{x.description}</span></li>)}</ul>
          </div>
          {p.clients_markets && <div><h4 className="mb-1 font-semibold">Clients and markets</h4><p className="text-muted-foreground">{p.clients_markets}</p></div>}
          <div>
            <h4 className="mb-1 font-semibold">Strategic priorities</h4>
            <ul className="space-y-1">{p.strategic_priorities.map((x) => <li key={x.id}><span className="font-medium">{x.label}</span>{x.detail && <span className="text-muted-foreground"> · {x.detail}</span>}</li>)}</ul>
          </div>
          {p.constraints && <div><h4 className="mb-1 font-semibold">Constraints</h4><p className="text-muted-foreground">{p.constraints}</p></div>}
        </CardContent>
      </Card>
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>About the company</CardTitle>
        <CardDescription>Version {p.version}. Saving creates version {p.version + 1}.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5"><Label htmlFor="cp-name">Company name</Label>
            <Input id="cp-name" value={draft.name} onChange={(e) => set("name", e.target.value)} /></div>
          <div className="space-y-1.5"><Label htmlFor="cp-ind">Industry</Label>
            <Input id="cp-ind" placeholder="e.g. Digital advertising" value={draft.industry} onChange={(e) => set("industry", e.target.value)} /></div>
        </div>
        <div className="space-y-1.5"><Label htmlFor="cp-about">What the company does</Label>
          <Textarea id="cp-about" rows={3} placeholder="What you do, for whom, and how you make money" value={draft.about} onChange={(e) => set("about", e.target.value)} /></div>
        <div className="space-y-1.5"><Label htmlFor="cp-dom">Domains you serve <span className="text-muted-foreground font-normal">(comma separated)</span></Label>
          <Input id="cp-dom" value={domains} onChange={(e) => setDomains(e.target.value)} /></div>

        <div className="space-y-2">
          <Label>Products and services</Label>
          {draft.products_services.map((x, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[200px_1fr_auto]">
              <Input aria-label="Name" value={x.name} placeholder="Name"
                onChange={(e) => set("products_services", draft.products_services.map((y, j) => j === i ? { ...y, name: e.target.value } : y))} />
              <Input aria-label="Description" value={x.description} placeholder="What it is and who uses it"
                onChange={(e) => set("products_services", draft.products_services.map((y, j) => j === i ? { ...y, description: e.target.value } : y))} />
              <Button variant="ghost" size="icon" aria-label="Remove" onClick={() => set("products_services", draft.products_services.filter((_, j) => j !== i))}><Trash2 /></Button>
            </div>
          ))}
          <Button variant="outline" size="sm" onClick={() => set("products_services", [...draft.products_services, { name: "", description: "" }])}><Plus /> Add product or service</Button>
        </div>

        <div className="space-y-1.5"><Label htmlFor="cp-cli">Clients and markets</Label>
          <Textarea id="cp-cli" rows={2} placeholder="Who your customers are" value={draft.clients_markets ?? ""} onChange={(e) => set("clients_markets", e.target.value)} /></div>

        <div className="space-y-2">
          <Label>Strategic priorities</Label>
          {draft.strategic_priorities.map((x, i) => (
            <div key={x.id || i} className="grid gap-2 sm:grid-cols-[90px_220px_1fr_auto]">
              <code className="text-muted-foreground hidden self-center text-xs sm:block">{x.id || "new"}</code>
              <Input aria-label="Priority" placeholder="Priority" value={x.label}
                onChange={(e) => set("strategic_priorities", draft.strategic_priorities.map((y, j) => j === i ? { ...y, label: e.target.value } : y))} />
              <Input aria-label="Detail" value={x.detail ?? ""} placeholder="What it means here"
                onChange={(e) => set("strategic_priorities", draft.strategic_priorities.map((y, j) => j === i ? { ...y, detail: e.target.value } : y))} />
              <Button variant="ghost" size="icon" aria-label="Remove" onClick={() => set("strategic_priorities", draft.strategic_priorities.filter((_, j) => j !== i))}><Trash2 /></Button>
            </div>
          ))}
          <Button variant="outline" size="sm" onClick={() => set("strategic_priorities", [...draft.strategic_priorities, { id: "", label: "", detail: "" }])}><Plus /> Add priority</Button>
        </div>

        <div className="space-y-1.5"><Label htmlFor="cp-con">Constraints</Label>
          <Textarea id="cp-con" rows={2} placeholder="Budget, regulatory or technical limits" value={draft.constraints ?? ""} onChange={(e) => set("constraints", e.target.value)} /></div>
        <div className="space-y-1.5"><Label htmlFor="cp-note">Change note</Label>
          <Input id="cp-note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Optional" /></div>

        <div className="text-muted-foreground text-xs">
          Last saved by {view.versions[0]?.created_by} on {fmtDate(view.versions[0]?.created_at)}
        </div>
      </CardContent>
      <CardFooter className="justify-between gap-3">
        <span className="text-sm">{msg && <span className="text-success">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</span>
        <Button onClick={save} disabled={busy}>Save new version</Button>
      </CardFooter>
    </Card>
  )
}
