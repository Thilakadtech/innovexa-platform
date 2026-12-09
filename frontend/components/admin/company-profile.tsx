"use client"

import { useEffect, useState } from "react"
import { Building2, Eye, Loader2, PenLine, Plus, Sparkles, Trash2 } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { FileDrop } from "@/components/file-drop"
import { apiFetch, type Attachment } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import type { CompanyProfile, CompanyProfileView } from "@/lib/types"

function cleanOf(d: CompanyProfile, domains: string) {
  return {
    name: d.name, industry: d.industry, about: d.about, clients_markets: d.clients_markets ?? "", constraints: d.constraints ?? "",
    domains: domains.split(",").map((x) => x.trim()).filter(Boolean),
    products_services: d.products_services.filter((x) => x.name.trim()),
    strategic_priorities: d.strategic_priorities.filter((x) => x.label.trim()).map((x) => ({ ...x, id: x.id || null })),
  }
}

/** The company context every AI assessment is judged against. Read-only for everyone; admins edit (new version). */
export function CompanyProfileCard({ editable = false }: { editable?: boolean }) {
  const [view, setView] = useState<CompanyProfileView | null>(null)
  const [draft, setDraft] = useState<CompanyProfile | null>(null)
  const [domains, setDomains] = useState("")
  const [note, setNote] = useState("")
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState<"preview" | "edit">("preview")
  const [filled, setFilled] = useState<ProfileDraftResult | null>(null)

  const load = (v: CompanyProfileView) => {
    setView(v)
    const d = structuredClone(v.active)
    if (d.industry === "Not set yet") { d.industry = ""; d.about = "" } // empty template: show placeholders, not filler
    setDraft(d)
    setDomains((v.active.domains ?? []).join(", "))
    setMode((m) => (d.about.trim() ? m : "edit"))
  }
  useEffect(() => {
    apiFetch<CompanyProfileView>("/api/company-profile").then(load).catch((e) => setError(e.message))
  }, [])

  if (!view || !draft) return <p className="text-muted-foreground text-sm">{error || "Loading company profile…"}</p>
  const p = view.active
  const set = <K extends keyof CompanyProfile>(k: K, v: CompanyProfile[K]) => setDraft({ ...draft, [k]: v })

  function cleanBody() { return cleanOf(draft!, domains) }
  const save = async () => {
    setBusy(true)
    setMsg("")
    setError("")
    try {
      const body = { ...cleanBody(), note: note || null }
      const v = await apiFetch<CompanyProfileView>("/api/company-profile", { method: "PUT", body: JSON.stringify(body) })
      load(v)
      setNote("")
      setFilled(null)
      setMode("preview")
      setMsg(`Saved as version ${v.active.version}. New evaluations use it.`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!editable) return <ProfileView p={p} />

  const dirty = JSON.stringify(cleanBody()) !== JSON.stringify(cleanOf(p, (p.domains ?? []).join(", ")))
  const applyDraft = (r: ProfileDraftResult) => {
    const d = r.draft
    // The draft is unsaved until the admin saves a new version, so AI text replaces a field when it has
    // something; the company name is only filled when it is still blank.
    const keep = (mine: string | null | undefined, ai: string) => (ai?.trim() ? ai.trim() : (mine ?? ""))
    const names = new Set(draft.products_services.map((x) => x.name.trim().toLowerCase()).filter(Boolean))
    const labels = new Set(draft.strategic_priorities.map((x) => x.label.trim().toLowerCase()).filter(Boolean))
    const doms = domains.split(",").map((x) => x.trim()).filter(Boolean)
    for (const x of d.domains) if (!doms.some((y) => y.toLowerCase() === x.toLowerCase())) doms.push(x)
    setDomains(doms.join(", "))
    setDraft({
      ...draft,
      name: draft.name.trim() || d.name,
      industry: keep(draft.industry, d.industry),
      about: keep(draft.about, d.about),
      clients_markets: keep(draft.clients_markets, d.clients_markets),
      constraints: keep(draft.constraints, d.constraints),
      products_services: [...draft.products_services.filter((x) => x.name.trim()),
        ...d.products_services.filter((x) => x.name && !names.has(x.name.toLowerCase())).map((x) => ({ name: x.name.slice(0, 80), description: (x.description ?? "").slice(0, 300) }))],
      strategic_priorities: [...draft.strategic_priorities.filter((x) => x.label.trim()),
        ...d.strategic_priorities.filter((x) => x.label && !labels.has(x.label.toLowerCase())).map((x) => ({ id: "", label: x.label.slice(0, 80), detail: (x.detail ?? "").slice(0, 300) }))],
    })
    setNote((n) => n || `Drafted from ${r.sources.length} document(s)${r.ai ? ` by ${r.by}` : ""}`)
    setFilled(r)
    setMode("preview")
  }

  return (
    <div className="space-y-6">
      <CompanyDocs onDraft={applyDraft} />
      {filled && (
        <div role="status" className="bg-accent flex items-start gap-2 rounded-lg px-4 py-3 text-sm">
          <Sparkles className="text-brand mt-0.5 size-4 shrink-0" aria-hidden />
          <div className="flex-1">
            <div className="font-medium">{filled.ai ? `${filled.by} drafted your profile` : "Profile filled from your files"}. Review it, edit anything, then save.</div>
            {filled.draft.summary && <p className="text-muted-foreground mt-1">{filled.draft.summary}</p>}
            {filled.note && <p className="text-muted-foreground mt-1 text-xs">{filled.note}</p>}
          </div>
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" aria-label="Profile view" className="bg-muted inline-flex rounded-lg p-1">
          {(["preview", "edit"] as const).map((m) => (
            <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${mode === m ? "bg-card text-navy shadow-sm" : "text-muted-foreground hover:text-navy"}`}>
              {m === "preview" ? <><Eye className="mr-1.5 inline size-4" />Profile</> : <><PenLine className="mr-1.5 inline size-4" />Edit</>}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3">
          {dirty && <Badge variant="warning">Unsaved changes</Badge>}
          <Button onClick={save} disabled={busy || !dirty}>Save as version {p.version + 1}</Button>
        </div>
      </div>
      {(msg || error) && <p className="text-sm">{msg && <span className="text-success">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</p>}
      {mode === "preview" ? <ProfileView p={{ ...draft, domains: domains.split(",").map((x) => x.trim()).filter(Boolean) }} /> : (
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
    </Card>
      )}
    </div>
  )
}

function ProfileView({ p }: { p: CompanyProfile }) {
  const empty = !p.about?.trim() && !p.products_services.length
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Building2 className="text-primary size-5" /> {p.name || "Your company"}</CardTitle>
        <CardDescription>{p.industry || "Industry not set"}{p.version ? ` · version ${p.version}` : ""}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5 text-sm">
        {empty && <p className="text-muted-foreground">Nothing here yet. Upload company documents above or switch to Edit.</p>}
        {p.about && <p>{p.about}</p>}
        {!!p.domains.length && <div className="flex flex-wrap gap-1.5">{p.domains.map((d) => <Badge key={d} variant="secondary">{d}</Badge>)}</div>}
        {!!p.products_services.length && (
          <div>
            <h4 className="mb-1 font-semibold">Products and services</h4>
            <ul className="space-y-1">{p.products_services.map((x, i) => <li key={i}><span className="font-medium">{x.name}</span> <span className="text-muted-foreground">{x.description}</span></li>)}</ul>
          </div>
        )}
        {p.clients_markets && <div><h4 className="mb-1 font-semibold">Clients and markets</h4><p className="text-muted-foreground whitespace-pre-wrap">{p.clients_markets}</p></div>}
        {!!p.strategic_priorities.length && (
          <div>
            <h4 className="mb-1 font-semibold">Strategic priorities</h4>
            <ul className="space-y-1">{p.strategic_priorities.map((x, i) => <li key={x.id || i}><span className="font-medium">{x.label}</span>{x.detail && <span className="text-muted-foreground"> · {x.detail}</span>}</li>)}</ul>
          </div>
        )}
        {p.constraints && <div><h4 className="mb-1 font-semibold">Constraints</h4><p className="text-muted-foreground">{p.constraints}</p></div>}
      </CardContent>
    </Card>
  )
}

interface ProfileDraftResult {
  draft: {
    name: string; industry: string; about: string; domains: string[]; products_services: { name: string; description: string }[]
    clients_markets: string; strategic_priorities: { label: string; detail: string }[]; constraints: string; summary: string
  }
  by: string; ai: boolean; note: string | null; sources: string[]
}

/** Company documents and client details: AI turns them into a profile draft for the admin to review. */
function CompanyDocs({ onDraft }: { onDraft: (r: ProfileDraftResult) => void }) {
  const [files, setFiles] = useState<Attachment[]>([])
  const [clients, setClients] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  useEffect(() => { apiFetch<Attachment[]>("/api/files?purpose=company").then(setFiles).catch(() => {}) }, [])

  const run = async (list: Attachment[]) => {
    const ids = list.filter((f) => f.text_chars > 0).map((f) => f.id)
    if (!ids.length && !clients.trim()) return
    setBusy(true)
    setError("")
    try {
      onDraft(await apiFetch<ProfileDraftResult>("/api/company-profile/draft", { method: "POST", body: JSON.stringify({ file_ids: ids, notes: clients }) }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Sparkles className="text-brand size-5" /> Set up from documents</CardTitle>
        <CardDescription>Upload a company deck, website copy or annual report, and add client details. AI drafts the profile for you to check.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-1.5">
          <Label>Company documents</Label>
          <FileDrop purpose="company" files={files} onChange={(list, added) => { setFiles(list); if (added.length) run(list) }} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="cp-clients">Client details <span className="text-muted-foreground font-normal">(optional)</span></Label>
          <Textarea id="cp-clients" rows={7} value={clients} onChange={(e) => setClients(e.target.value)}
            placeholder="Key clients, segments, regions and what you do for them" />
        </div>
      </CardContent>
      <CardFooter className="justify-between gap-3">
        <span className="text-sm">{busy ? <span role="status" className="text-muted-foreground flex items-center gap-2"><Loader2 className="size-4 animate-spin" /> Reading and summarising…</span>
          : error && <span className="text-destructive">{error}</span>}</span>
        <Button variant="outline" onClick={() => run(files)} disabled={busy || (!files.some((f) => f.text_chars > 0) && !clients.trim())}>
          <Sparkles /> Summarise into profile
        </Button>
      </CardFooter>
    </Card>
  )
}
