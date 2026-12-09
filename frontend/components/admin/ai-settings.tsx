"use client"

import { useEffect, useState } from "react"
import { CheckCircle2, CircleDashed, KeyRound, Loader2, PlugZap, ServerCog, ShieldCheck, Trash2 } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { apiFetch } from "@/lib/api"
import type { Meta, ProviderInfo } from "@/lib/types"

const BLURB: Record<string, string> = {
  gemini: "Google AI Studio or Vertex key",
  anthropic: "Anthropic Console key",
  openai: "OpenAI, Azure OpenAI, Groq, a local server or any OpenAI-compatible endpoint",
}

function KeyStatus({ p }: { p: ProviderInfo }) {
  if (p.key_source === "company") return <Badge variant="success"><ShieldCheck /> Your key ····{p.key_hint}</Badge>
  if (p.key_source === "server") return <Badge variant="info"><ServerCog /> Server key</Badge>
  return <Badge variant="neutral"><CircleDashed /> Not connected</Badge>
}

function KeyDialog({ p, onClose, onSaved }: { p: ProviderInfo; onClose: () => void; onSaved: (m: Meta) => void }) {
  const [key, setKey] = useState("")
  const [base, setBase] = useState(p.base_url ?? "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const hasCompanyKey = p.key_source === "company"
  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError("")
    try {
      const m = await apiFetch<Meta>(`/api/ai/keys/${p.name}`, { method: "PUT", body: JSON.stringify({ api_key: key || null, base_url: base || null }) })
      setKey("")
      onSaved(m)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form onSubmit={save} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{hasCompanyKey ? "Change" : "Connect"} {p.label}</DialogTitle>
            <DialogDescription>The key is encrypted on the server and never shown again. Only your company uses it.</DialogDescription>
          </DialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor="api-key">API key</Label>
            <Input id="api-key" type="password" autoComplete="off" spellCheck={false} value={key} onChange={(e) => setKey(e.target.value)}
              placeholder={hasCompanyKey ? `Keep the current key (····${p.key_hint})` : "Paste the key"} required={!hasCompanyKey} />
          </div>
          {p.name === "openai" && (
            <div className="space-y-1.5">
              <Label htmlFor="base-url">Endpoint URL <span className="text-muted-foreground font-normal">(optional)</span></Label>
              <Input id="base-url" type="url" value={base} onChange={(e) => setBase(e.target.value)} placeholder="https://api.openai.com/v1" />
            </div>
          )}
          {error && <p role="alert" className="text-destructive text-sm">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy && <Loader2 className="animate-spin" />} Save key</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function AiSettings() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [provider, setProvider] = useState("auto")
  const [model, setModel] = useState("")
  const [editing, setEditing] = useState<ProviderInfo | null>(null)
  const [tests, setTests] = useState<Record<string, { ok: boolean; detail: string } | "busy">>({})
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")

  const load = (m: Meta) => {
    setMeta(m)
    setProvider(m.ai.default_provider === "none" ? "offline" : m.ai.default_provider)
    setModel(m.ai.default_model ?? "")
  }
  useEffect(() => { apiFetch<Meta>("/api/meta").then(load).catch((e) => setError(e.message)) }, [])

  const saveDefault = async () => {
    setMsg("")
    setError("")
    try {
      const m = await apiFetch<Meta>("/api/ai/settings", { method: "PUT", body: JSON.stringify({ provider, model: model || null }) })
      load(m)
      const label = m.ai.providers.find((x) => x.name === m.ai.resolved_provider)?.label ?? m.ai.resolved_provider
      setMsg(`Saved. New evaluations and summaries use ${label}.`)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const test = async (name: string, m?: string) => {
    setTests((t) => ({ ...t, [name]: "busy" }))
    try {
      const r = await apiFetch<{ ok: boolean; detail: string }>("/api/ai/test", { method: "POST", body: JSON.stringify({ provider: name, model: m || null }) })
      setTests((t) => ({ ...t, [name]: r }))
    } catch (e) {
      setTests((t) => ({ ...t, [name]: { ok: false, detail: (e as Error).message } }))
    }
  }
  const remove = async (p: ProviderInfo) => {
    try { load(await apiFetch<Meta>(`/api/ai/keys/${p.name}`, { method: "DELETE" })) } catch (e) { setError((e as Error).message) }
  }

  if (!meta) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  const live = meta.ai.providers.filter((x) => x.key_env)
  const p = meta.ai.providers.find((x) => x.name === provider)

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Connect a model</CardTitle>
          <CardDescription>Use your company&apos;s own API key. Without one, the server&apos;s key is used, then the offline rubric.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-3">
          {live.map((x) => {
            const t = tests[x.name]
            return (
              <div key={x.name} className="flex flex-col gap-3 rounded-xl border p-4">
                <div className="flex items-start gap-3">
                  <span className="bg-muted grid size-9 shrink-0 place-items-center rounded-lg"><KeyRound className="size-4" aria-hidden /></span>
                  <div className="min-w-0">
                    <div className="font-semibold">{x.label}</div>
                    <div className="text-muted-foreground text-xs">{BLURB[x.name]}</div>
                  </div>
                </div>
                <div><KeyStatus p={x} /></div>
                {t && t !== "busy" && (
                  <p role="status" className={`text-xs ${t.ok ? "text-success" : "text-destructive"}`}>{t.ok ? <CheckCircle2 className="mr-1 inline size-3.5" /> : null}{t.detail}</p>
                )}
                <div className="mt-auto flex flex-wrap gap-2">
                  <Button size="sm" variant={x.key_source === "company" ? "outline" : "default"} onClick={() => setEditing(x)}>
                    {x.key_source === "company" ? "Change key" : "Connect"}
                  </Button>
                  {x.configured && (
                    <Button size="sm" variant="outline" onClick={() => test(x.name)} disabled={t === "busy"}>
                      {t === "busy" ? <Loader2 className="animate-spin" /> : <PlugZap />} Test
                    </Button>
                  )}
                  {x.key_source === "company" && (
                    <Button size="icon" variant="ghost" className="size-8" aria-label={`Remove ${x.label} key`} title="Remove key" onClick={() => remove(x)}><Trash2 /></Button>
                  )}
                </div>
              </div>
            )
          })}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Default model</CardTitle>
          <CardDescription>Used to evaluate ideas and summarise uploaded documents.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label>Provider</Label>
            <Select value={provider} onValueChange={(v) => { setProvider(v); setModel("") }}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="auto">Automatic (first connected, else offline)</SelectItem>
                {meta.ai.providers.map((x) => (
                  <SelectItem key={x.name} value={x.name} disabled={!x.configured}>{x.label}{!x.configured && " · connect first"}</SelectItem>
                ))}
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
        <CardFooter className="flex-wrap justify-between gap-3">
          <span className="text-sm">{msg && <span className="text-success">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</span>
          <div className="flex gap-2">
            {p && p.name !== "offline" && p.configured && <Button variant="outline" onClick={() => test(p.name, model)}>Test this model</Button>}
            <Button onClick={saveDefault}>Save</Button>
          </div>
        </CardFooter>
      </Card>
      <p className="text-muted-foreground text-xs">If the model fails, the offline rubric is used and the result is labelled. AI never approves or rejects ideas.</p>
      {editing && <KeyDialog key={editing.name} p={editing} onClose={() => setEditing(null)} onSaved={(m) => { load(m); setEditing(null); setMsg("Key saved.") }} />}
    </div>
  )
}
