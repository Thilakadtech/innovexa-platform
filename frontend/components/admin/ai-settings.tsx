"use client"

import { useState, useEffect } from "react"
import {
  Building, CheckCircle2, CircleDashed, KeyRound, Loader2, Pencil, PlugZap, Plus, Search, ServerCog, ShieldCheck, Trash2,
} from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { apiFetch } from "@/lib/api"
import { StoredKey } from "@/components/admin/stored-key"
import type { Meta, ProviderInfo } from "@/lib/types"

type AI = Meta["ai"]
type Kind = "openai" | "gemini" | "anthropic"

/** Common providers. Most speak the OpenAI API, so a name, endpoint, key and model id is all it takes. */
const PRESETS: { label: string; kind: Kind; base_url: string; hint: string }[] = [
  { label: "Groq", kind: "openai", base_url: "https://api.groq.com/openai/v1", hint: "Fast open models" },
  { label: "xAI Grok", kind: "openai", base_url: "https://api.x.ai/v1", hint: "Grok models" },
  { label: "DeepSeek", kind: "openai", base_url: "https://api.deepseek.com/v1", hint: "DeepSeek chat and reasoning" },
  { label: "Mistral", kind: "openai", base_url: "https://api.mistral.ai/v1", hint: "Mistral models" },
  { label: "OpenRouter", kind: "openai", base_url: "https://openrouter.ai/api/v1", hint: "Many models, some free (:free)" },
  { label: "NVIDIA", kind: "openai", base_url: "https://integrate.api.nvidia.com/v1", hint: "Free developer credits (build.nvidia.com)" },
  { label: "Together AI", kind: "openai", base_url: "https://api.together.xyz/v1", hint: "Open models" },
  { label: "Fireworks", kind: "openai", base_url: "https://api.fireworks.ai/inference/v1", hint: "Open models" },
  { label: "Perplexity", kind: "openai", base_url: "https://api.perplexity.ai", hint: "Sonar models" },
  { label: "Cerebras", kind: "openai", base_url: "https://api.cerebras.ai/v1", hint: "Fast open models" },
  { label: "OpenAI", kind: "openai", base_url: "https://api.openai.com/v1", hint: "GPT models" },
  { label: "Google Gemini", kind: "gemini", base_url: "", hint: "Native Gemini API" },
  { label: "Anthropic Claude", kind: "anthropic", base_url: "", hint: "Native Claude API" },
  { label: "Ollama (local)", kind: "openai", base_url: "http://localhost:11434/v1", hint: "A model on your own server" },
  { label: "Other", kind: "openai", base_url: "", hint: "Any OpenAI-compatible endpoint" },
]

const host = (u?: string | null) => { try { return u ? new URL(u).host : "" } catch { return u ?? "" } }

function KeyStatus({ p }: { p: ProviderInfo }) {
  if (p.scope === "platform") return <Badge variant="info"><Building /> Provided by Innovexa</Badge>
  if (p.key_source === "company" || (p.custom && p.key_hint)) return <Badge variant="success"><ShieldCheck /> Key ····{p.key_hint}</Badge>
  if (p.custom && p.configured) return <Badge variant="success"><ShieldCheck /> No key needed</Badge>
  if (p.key_source === "server") return <Badge variant="info"><ServerCog /> Server key</Badge>
  return <Badge variant="neutral"><CircleDashed /> Not connected</Badge>
}

/** Add or edit a model entry. */
function ModelDialog({ entry, onClose, onSaved }: { entry: ProviderInfo | "new"; onClose: () => void; onSaved: (ai: AI) => void }) {
  const editing = entry !== "new" ? entry : null
  const [step, setStep] = useState<"pick" | "form">(editing ? "form" : "pick")
  const [label, setLabel] = useState(editing?.label ?? "")
  const [kind, setKind] = useState<Kind>(editing?.kind ?? "openai")
  const [base, setBase] = useState(editing?.base_url ?? "")
  const [model, setModel] = useState(editing?.model ?? "")
  const [key, setKey] = useState("")
  const [maxIn, setMaxIn] = useState(editing?.max_input_tokens ? String(editing.max_input_tokens) : "")
  const [found, setFound] = useState<string[]>([])
  const [finding, setFinding] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const pick = (p: (typeof PRESETS)[number]) => {
    setLabel(p.label === "Other" ? "" : p.label)
    setKind(p.kind)
    setBase(p.base_url)
    setStep("form")
  }
  const find = async () => {
    setFinding("busy")
    try {
      const r = await apiFetch<{ ok: boolean; models: string[]; detail: string }>("/api/ai/models/discover", {
        method: "POST", body: JSON.stringify({ kind, base_url: base || null, api_key: key || null, model_id: editing?.name ?? null }),
      })
      setFound(r.models)
      setFinding(r.ok ? `${r.models.length} models found. Pick one below.` : r.detail)
    } catch (e) {
      setFinding((e as Error).message)
    }
  }
  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError("")
    try {
      const body = JSON.stringify({ label, kind, base_url: kind === "openai" ? base : null, model, api_key: key || null,
        max_input_tokens: maxIn ? Number(maxIn) : null })
      const r = editing
        ? await apiFetch<{ ai: AI }>(`/api/ai/models/${editing.name}`, { method: "PUT", body })
        : await apiFetch<{ ai: AI }>("/api/ai/models", { method: "POST", body })
      onSaved(r.ai)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        {step === "pick" ? (
          <>
            <DialogHeader>
              <DialogTitle>Add a model</DialogTitle>
              <DialogDescription>Pick a provider. You&apos;ll add the key and model next.</DialogDescription>
            </DialogHeader>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {PRESETS.map((p) => (
                <button key={p.label} type="button" onClick={() => pick(p)}
                  className="hover:border-brand hover:bg-accent focus-visible:ring-ring cursor-pointer rounded-lg border p-3 text-left transition-colors focus-visible:ring-2 focus-visible:outline-none">
                  <span className="block text-sm font-medium">{p.label}</span>
                  <span className="text-muted-foreground block text-xs">{p.hint}</span>
                </button>
              ))}
            </div>
          </>
        ) : (
          <form onSubmit={save} className="space-y-4">
            <DialogHeader>
              <DialogTitle>{editing ? `Edit ${editing.label}` : `Add ${label || "a model"}`}</DialogTitle>
              <DialogDescription>The key is encrypted on the server. Admins can show or copy it after verifying.</DialogDescription>
            </DialogHeader>
            <div className="space-y-1.5"><Label htmlFor="m-label">Name</Label>
              <Input id="m-label" required maxLength={60} value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Groq Llama" /></div>
            {kind === "openai" && (
              <div className="space-y-1.5"><Label htmlFor="m-base">Endpoint URL</Label>
                <Input id="m-base" required type="url" value={base} onChange={(e) => setBase(e.target.value)} placeholder="https://…/v1" /></div>
            )}
            {editing?.key_hint && editing.scope !== "platform" && (
              <div className="space-y-1.5"><Label>Current API key</Label><StoredKey credId={editing.name} hint={editing.key_hint} /></div>
            )}
            <div className="space-y-1.5"><Label htmlFor="m-key">{editing?.key_hint ? "Replace key (optional)" : "API key"}</Label>
              <Input id="m-key" type="password" autoComplete="off" spellCheck={false} value={key} onChange={(e) => setKey(e.target.value)}
                placeholder={editing?.key_hint ? `Keep the current key (····${editing.key_hint})` : "Paste the key"} /></div>
            <div className="space-y-1.5">
              <div className="flex items-end justify-between gap-2">
                <Label htmlFor="m-model">Model</Label>
                <Button type="button" variant="ghost" size="sm" onClick={find} disabled={finding === "busy" || (kind === "openai" && !base)}>
                  {finding === "busy" ? <Loader2 className="animate-spin" /> : <Search />} Find models
                </Button>
              </div>
              <Input id="m-model" required list="m-found" value={model} onChange={(e) => setModel(e.target.value)} placeholder="Model id, or use Find models" />
              <datalist id="m-found">{found.map((m) => <option key={m} value={m} />)}</datalist>
              {finding && finding !== "busy" && <p className="text-muted-foreground text-xs">{finding}</p>}
            </div>
            <div className="space-y-1.5"><Label htmlFor="m-max">Max input tokens (optional)</Label>
              <Input id="m-max" type="number" min={1500} step={500} inputMode="numeric" value={maxIn}
                onChange={(e) => setMaxIn(e.target.value)} placeholder="Leave blank to detect automatically" />
              <p className="text-muted-foreground text-xs">For plans with a small per-minute limit (Groq&apos;s free tier allows about 6,000 to 8,000). Long attachments are shortened to fit.</p></div>
            {error && <p role="alert" className="text-destructive text-sm">{error}</p>}
            <DialogFooter>
              {!editing && <Button type="button" variant="ghost" onClick={() => setStep("pick")}>Back</Button>}
              <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
              <Button type="submit" disabled={busy}>{busy && <Loader2 className="animate-spin" />} {editing ? "Save" : "Add model"}</Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

/** Key for a built-in provider (Gemini, Claude, OpenAI). */
function KeyDialog({ p, onClose, onSaved }: { p: ProviderInfo; onClose: () => void; onSaved: (ai: AI) => void }) {
  const [key, setKey] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const has = p.key_source === "company"
  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError("")
    try {
      onSaved((await apiFetch<{ ai: AI }>(`/api/ai/keys/${p.name}`, { method: "PUT", body: JSON.stringify({ api_key: key || null, base_url: p.base_url ?? null }) })).ai)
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
            <DialogTitle>{has ? "Change" : "Connect"} {p.label}</DialogTitle>
            <DialogDescription>The key is encrypted on the server. Admins can show or copy it after verifying.</DialogDescription>
          </DialogHeader>
          {has && p.key_hint && <div className="space-y-1.5"><Label>Current API key</Label><StoredKey credId={p.name} hint={p.key_hint} /></div>}
          <div className="space-y-1.5"><Label htmlFor="api-key">{has ? "Replace key (optional)" : "API key"}</Label>
            <Input id="api-key" type="password" autoComplete="off" spellCheck={false} value={key} onChange={(e) => setKey(e.target.value)}
              placeholder={has ? `Keep the current key (····${p.key_hint})` : "Paste the key"} required={!has} /></div>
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

export function AiSettings({ platform = false }: { platform?: boolean }) {
  const [ai, setAi] = useState<AI | null>(null)
  const [provider, setProvider] = useState("auto")
  const [model, setModel] = useState("")
  const [editingKey, setEditingKey] = useState<ProviderInfo | null>(null)
  const [editingModel, setEditingModel] = useState<ProviderInfo | "new" | null>(null)
  const [tests, setTests] = useState<Record<string, { ok: boolean; detail: string } | "busy">>({})
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")

  const load = (a: AI) => {
    setAi(a)
    setProvider(a.default_provider === "none" ? "offline" : a.default_provider)
    setModel(a.default_model ?? "")
  }
  useEffect(() => { apiFetch<{ ai: AI }>("/api/ai/view").then((r) => load(r.ai)).catch((e) => setError(e.message)) }, [])

  const run = async (fn: () => Promise<{ ai: AI }>, ok?: string) => {
    setError("")
    setMsg("")
    try { load((await fn()).ai); if (ok) setMsg(ok) } catch (e) { setError((e as Error).message) }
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
  const saveDefault = () => run(async () => {
    const m = await apiFetch<Meta>("/api/ai/settings", { method: "PUT", body: JSON.stringify({ provider, model: model || null }) })
    return { ai: m.ai }
  }, "Saved. New evaluations and summaries use it.")

  if (!ai) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  const builtins = ai.providers.filter((x) => !x.custom && x.key_env)
  const mine = ai.providers.filter((x) => x.custom && x.scope === "company")
  const shared = ai.providers.filter((x) => x.custom && x.scope === "platform")
  const p = ai.providers.find((x) => x.name === provider)

  const Row = ({ x }: { x: ProviderInfo }) => {
    const t = tests[x.name]
    return (
      <li className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <span className="bg-muted grid size-9 shrink-0 place-items-center rounded-lg"><KeyRound className="size-4" aria-hidden /></span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2"><span className="font-semibold">{x.label}</span><KeyStatus p={x} /></div>
            <div className="text-muted-foreground truncate text-xs">
              {x.custom ? `${x.model} · ${x.kind === "openai" ? host(x.base_url) : x.kind === "gemini" ? "Gemini API" : "Claude API"}` : `Built in · default ${x.default_model || "set a model"}`}
            </div>
            {t && t !== "busy" && (
              <p role="status" className={`mt-1 text-xs ${t.ok ? "text-success" : "text-destructive"}`}>{t.ok && <CheckCircle2 className="mr-1 inline size-3.5" />}{t.detail}</p>
            )}
          </div>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          {x.configured && (
            <Button size="sm" variant="outline" onClick={() => test(x.name)} disabled={t === "busy"}>
              {t === "busy" ? <Loader2 className="animate-spin" /> : <PlugZap />} Test
            </Button>
          )}
          {x.custom && x.scope === "company" && (
            <>
              <Button size="sm" variant="outline" onClick={() => setEditingModel(x)}><Pencil /> Edit</Button>
              <Button size="icon" variant="ghost" className="size-8" aria-label={`Delete ${x.label}`} title="Delete"
                onClick={() => run(() => apiFetch(`/api/ai/models/${x.name}`, { method: "DELETE" }), `${x.label} deleted.`)}><Trash2 /></Button>
            </>
          )}
          {!x.custom && (
            <>
              <Button size="sm" variant={x.key_source === "company" ? "outline" : "default"} onClick={() => setEditingKey(x)}>
                {x.key_source === "company" ? "Change key" : "Connect"}
              </Button>
              {x.key_source === "company" && (
                <Button size="icon" variant="ghost" className="size-8" aria-label={`Remove ${x.label} key`} title="Remove key"
                  onClick={() => run(() => apiFetch(`/api/ai/keys/${x.name}`, { method: "DELETE" }), "Key removed.")}><Trash2 /></Button>
              )}
            </>
          )}
        </div>
      </li>
    )
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-3">
          <div className="space-y-1.5">
            <CardTitle>{platform ? "Shared models" : "Your models"}</CardTitle>
            <CardDescription>{platform
              ? "Every company can use these. Companies never see the keys."
              : "Add any provider, such as Groq, Grok, DeepSeek or Mistral, with your own key."}</CardDescription>
          </div>
          <Button onClick={() => setEditingModel("new")}><Plus /> Add model</Button>
        </CardHeader>
        <CardContent className="space-y-4">
          {mine.length > 0
            ? <ul className="divide-y rounded-xl border">{mine.map((x) => <Row key={x.name} x={x} />)}</ul>
            : <p className="text-muted-foreground rounded-xl border border-dashed p-4 text-center text-sm">No models added yet.</p>}
          {!platform && <div>
            <h3 className="text-muted-foreground mb-2 text-xs font-semibold tracking-wider uppercase">Built in</h3>
            <ul className="divide-y rounded-xl border">{builtins.map((x) => <Row key={x.name} x={x} />)}</ul>
          </div>}
          {!platform && shared.length > 0 && (
            <div>
              <h3 className="text-muted-foreground mb-2 text-xs font-semibold tracking-wider uppercase">Provided by Innovexa</h3>
              <ul className="divide-y rounded-xl border">{shared.map((x) => <Row key={x.name} x={x} />)}</ul>
            </div>
          )}
          {(msg || error) && <p className="text-sm">{msg && <span className="text-success">{msg}</span>}{error && <span className="text-destructive">{error}</span>}</p>}
        </CardContent>
      </Card>

      {!platform && (
        <Card>
          <CardHeader>
            <CardTitle>Default model</CardTitle>
            <CardDescription>Used to evaluate ideas and summarise uploaded documents.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label>Model</Label>
              <Select value={provider} onValueChange={(v) => { setProvider(v); setModel("") }}>
                <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="auto">Automatic (first connected, else offline)</SelectItem>
                  {ai.providers.map((x) => (
                    <SelectItem key={x.name} value={x.name} disabled={!x.configured}>
                      {x.label}{x.custom ? ` · ${x.model}` : ""}{!x.configured && " · connect first"}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {p && !p.custom && p.name !== "offline" && (
              <div className="space-y-1.5">
                <Label htmlFor="model">Model id</Label>
                <Input id="model" list="settings-models" value={model} onChange={(e) => setModel(e.target.value)} placeholder={p.default_model || "model id"} />
                <datalist id="settings-models">{p.suggested_models.map((m) => <option key={m} value={m} />)}</datalist>
              </div>
            )}
          </CardContent>
          <CardFooter className="flex-wrap justify-end gap-2">
            {p && p.name !== "offline" && p.configured && <Button variant="outline" onClick={() => test(p.name, model)}>Test</Button>}
            <Button onClick={saveDefault}>Save</Button>
          </CardFooter>
        </Card>
      )}
      <p className="text-muted-foreground text-xs">If a model fails, the offline rubric is used and the result is labelled. AI never approves or rejects ideas.</p>
      {editingKey && <KeyDialog key={editingKey.name} p={editingKey} onClose={() => setEditingKey(null)}
        onSaved={(a) => { load(a); setEditingKey(null); setMsg("Key saved.") }} />}
      {editingModel && <ModelDialog key={editingModel === "new" ? "new" : editingModel.name} entry={editingModel} onClose={() => setEditingModel(null)}
        onSaved={(a) => { load(a); setEditingModel(null); setMsg("Model saved.") }} />}
    </div>
  )
}
