"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { Suspense, useEffect, useRef, useState } from "react"
import { ArrowLeft, Check, Loader2, MessageSquareText, Save, Send, Sparkles, Undo2, UserCheck, X } from "lucide-react"

import { FileDrop } from "@/components/file-drop"
import { EMPTY_IDEA, IdeaForm, ideaPayload, ideaValid, type IdeaFields } from "@/components/idea/idea-form"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { PageHeader } from "@/components/page-header"
import { Card, CardContent } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { apiFetch, getSession, homeFor, type Attachment } from "@/lib/api"
import type { IdeaDetail, IdeaDetails } from "@/lib/types"
import { cn } from "@/lib/utils"

interface Draft {
  title: string; description: string; expected_impact: string; problem: string; solution: string
  affected_people: string; evidence: string; summary: string
}
interface DraftResult { draft: Draft; by: string; ai: boolean; note: string | null }

const STORE = "innovexa:idea-draft"

/** Fill only what the person hasn't written yet: their own words always win. */
function merge(v: IdeaFields, d: Draft): IdeaFields {
  const keep = (mine: string, ai: string) => (mine.trim() ? mine : ai)
  const details: IdeaDetails = { ...v.details }
  for (const k of ["problem", "solution", "affected_people", "evidence"] as const) details[k] = keep(details[k] ?? "", d[k] ?? "")
  return {
    ...v,
    title: keep(v.title, d.title),
    description: keep(v.description, d.description),
    expected_impact: keep(v.expected_impact, d.expected_impact),
    details,
  }
}

/** What makes the AI assessment confident: a live checklist, never a gate (only the description is required). */
function readiness(v: IdeaFields) {
  const d = v.details
  return [
    { label: "Describe the idea", done: v.description.trim().length >= 10, required: true },
    { label: "Say what it changes (impact)", done: v.expected_impact.trim().length >= 5 },
    { label: "Pick a type", done: !!v.idea_type },
    { label: "Explain the problem or who benefits", done: !!(d.problem?.trim() || d.affected_people?.trim()) },
  ]
}

export default function SubmitPage() {
  return <Suspense fallback={<Skeleton className="h-96" />}><Submit /></Suspense>
}

function Submit() {
  const router = useRouter()
  const params = useSearchParams()
  const [value, setValue] = useState<IdeaFields>(() => {
    const text = params.get("text")
    if (text) return { ...EMPTY_IDEA, description: text }
    if (typeof window !== "undefined") {
      try { const s = localStorage.getItem(STORE); if (s) return { ...EMPTY_IDEA, ...JSON.parse(s) } } catch { /* ignore */ }
    }
    return EMPTY_IDEA
  })
  const [restored] = useState(() => !params.get("text") && typeof window !== "undefined" && !!localStorage.getItem(STORE))
  const [files, setFiles] = useState<Attachment[]>([])
  const [busy, setBusy] = useState(false)
  const [drafting, setDrafting] = useState(false)
  const [filled, setFilled] = useState<{ by: string; ai: boolean; note: string | null; before: IdeaFields } | null>(null)
  const [error, setError] = useState("")
  const [formKey, setFormKey] = useState(0)
  const [savedAt, setSavedAt] = useState<Date | null>(null)
  const first = useRef(true)
  const [leaving, setLeaving] = useState(false)
  const back = (() => { const u = getSession(); return u ? homeFor(u) : "/home" })()
  const dirty = !!(value.description.trim() || value.title.trim() || value.expected_impact.trim() || files.length)
  const cancel = () => (dirty ? setLeaving(true) : router.push(back))

  // Warn before closing the tab or reloading with unsent text (the draft is kept on this device either way).
  useEffect(() => {
    if (!dirty || busy) return
    const h = (e: BeforeUnloadEvent) => { e.preventDefault() }
    window.addEventListener("beforeunload", h)
    return () => window.removeEventListener("beforeunload", h)
  }, [dirty, busy])

  // Autosave the draft on this device so nothing is lost on a refresh or a closed tab.
  useEffect(() => {
    if (first.current) { first.current = false; return }
    const t = setTimeout(() => {
      if (value.description.trim() || value.title.trim()) { localStorage.setItem(STORE, JSON.stringify(value)); setSavedAt(new Date()) }
    }, 600)
    return () => clearTimeout(t)
  }, [value])

  const summarise = async (list: Attachment[]) => {
    const readable = list.filter((f) => f.text_chars > 0)
    if (!readable.length) return
    setDrafting(true)
    setError("")
    try {
      const r = await apiFetch<DraftResult>("/api/ideas/draft", {
        method: "POST", body: JSON.stringify({ file_ids: readable.map((f) => f.id), notes: value.description }),
      })
      setFilled({ by: r.by, ai: r.ai, note: r.note, before: value })
      setValue(merge(value, r.draft))
      setFormKey((k) => k + 1) // re-open "More detail" when the draft filled it
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setDrafting(false)
    }
  }

  const submit = async () => {
    setBusy(true)
    setError("")
    try {
      const d = await apiFetch<IdeaDetail>("/api/ideas", {
        method: "POST", body: JSON.stringify({ ...ideaPayload(value), attachment_ids: files.map((f) => f.id) }),
      })
      localStorage.removeItem(STORE)
      router.push(`/ideas/${d.idea.id}?new=1`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  const clear = () => { localStorage.removeItem(STORE); setValue(EMPTY_IDEA); setFilled(null); setSavedAt(null); setFormKey((k) => k + 1) }
  const checks = readiness(value)
  const score = checks.filter((c) => c.done).length

  return (
    <div className="w-full">
      <nav aria-label="Breadcrumb" className="mb-3">
        <button type="button" onClick={cancel} className="text-muted-foreground hover:text-navy inline-flex items-center gap-1 text-sm">
          <ArrowLeft className="size-4" /> Back
        </button>
      </nav>
      <PageHeader title="Share an idea" sub="Write it in your own words. AI adds structure and a first score; people make the decision."
        actions={<Button variant="outline" onClick={cancel}><X /> Cancel</Button>} />
      {restored && value.description && (
        <div role="status" className="bg-secondary text-secondary-foreground mb-4 flex flex-wrap items-center gap-2 rounded-xl px-4 py-2.5 text-sm">
          <Save className="size-4" aria-hidden /> We restored the draft you started earlier.
          <Button variant="ghost" size="sm" className="ml-auto" onClick={clear}>Start fresh</Button>
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card>
          <CardContent className="space-y-6">
            <section aria-labelledby="docs-h" className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h2 id="docs-h" className="text-sm font-semibold">Start from a document <span className="text-muted-foreground font-normal">(optional)</span></h2>
                {files.length > 0 && !drafting && (
                  <Button type="button" variant="ghost" size="sm" onClick={() => summarise(files)}><Sparkles /> Summarise again</Button>
                )}
              </div>
              <FileDrop purpose="idea" files={files} compact
                hint="AI reads them and fills the form. PDF, Word, PowerPoint, Excel or text, up to 10 MB."
                onChange={(list, added) => { setFiles(list); if (added.length) summarise(list) }} />
              {drafting && <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm"><Loader2 className="size-4 animate-spin" /> Reading your documents…</p>}
              {filled && !drafting && (
                <div role="status" className="bg-accent flex flex-wrap items-center gap-2 rounded-xl px-3 py-2 text-sm">
                  <Sparkles className="text-brand size-4" aria-hidden />
                  <span className="flex-1">
                    {filled.ai ? `Drafted by ${filled.by}.` : "Filled from your files."} Review and edit anything below.
                    {filled.note && <span className="text-muted-foreground block text-xs">{filled.note}</span>}
                  </span>
                  <Button type="button" variant="ghost" size="sm" onClick={() => { setValue(filled.before); setFilled(null); setFormKey((k) => k + 1) }}>
                    <Undo2 /> Undo
                  </Button>
                </div>
              )}
            </section>
            <IdeaForm key={formKey} value={value} onChange={setValue} />
          </CardContent>
        </Card>

        {/* Sticky side panel: progress, the submit action, and what happens next */}
        <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
          <Card className="gap-4">
            <CardContent className="space-y-4">
              <div>
                <div className="flex items-baseline justify-between">
                  <h2 className="text-sm font-semibold">Idea strength</h2>
                  <span className="text-muted-foreground text-xs tabular-nums">{score} of {checks.length}</span>
                </div>
                <div className="mt-2 flex gap-1" aria-hidden>{checks.map((c, i) => <span key={i} className={cn("h-1.5 flex-1 rounded-full", c.done ? "bg-teal" : "bg-muted")} />)}</div>
              </div>
              <ul className="space-y-2">
                {checks.map((c) => (
                  <li key={c.label} className="flex items-center gap-2.5 text-sm">
                    <span className={cn("grid size-5 shrink-0 place-items-center rounded-full border", c.done ? "bg-teal border-teal text-white" : "border-input")}>{c.done && <Check className="size-3" />}</span>
                    <span className={c.done ? "text-muted-foreground" : ""}>{c.label}{c.required && !c.done && <span className="text-destructive"> *</span>}</span>
                  </li>
                ))}
              </ul>
              {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
              <Button size="lg" className="w-full" onClick={submit} disabled={!ideaValid(value) || busy || drafting}>
                {busy ? <Loader2 className="animate-spin" /> : <Send />} {busy ? "Submitting…" : "Submit idea"}
              </Button>
              <Button variant="ghost" className="w-full" onClick={cancel} disabled={busy}>Cancel</Button>
              <p className="text-muted-foreground text-center text-xs" aria-live="polite">
                {savedAt ? `Draft saved on this device at ${savedAt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "Your words and files are always kept as written."}
              </p>
            </CardContent>
          </Card>
          <Card className="gap-3">
            <CardContent>
              <h2 className="mb-3 text-sm font-semibold">What happens next</h2>
              <ol className="space-y-3">
                {[
                  { icon: Sparkles, t: "AI scores it in seconds", d: "Against your company's priorities, with reasons you can read." },
                  { icon: UserCheck, t: "A reviewer triages it", d: "They check it and bring in the right experts." },
                  { icon: MessageSquareText, t: "You get a decision", d: "Approved, a request for detail, or a clear reason." },
                ].map((s, i) => (
                  <li key={s.t} className="flex gap-3">
                    <span className="bg-muted text-navy relative grid size-8 shrink-0 place-items-center rounded-lg"><s.icon className="size-4" /><span className="sr-only">Step {i + 1}</span></span>
                    <span><span className="block text-sm font-medium">{s.t}</span><span className="text-muted-foreground block text-xs">{s.d}</span></span>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </aside>
      </div>
      <Dialog open={leaving} onOpenChange={setLeaving}>
        <DialogContent className="rounded-2xl">
          <DialogHeader>
            <DialogTitle>Leave without submitting?</DialogTitle>
            <DialogDescription>Your idea hasn&apos;t been sent. You can keep the draft on this device and finish it later, or discard it.</DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2 sm:justify-between">
            <Button variant="ghost" onClick={() => setLeaving(false)}>Keep editing</Button>
            <div className="flex flex-col-reverse gap-2 sm:flex-row">
              <Button variant="outline" className="text-destructive" onClick={() => {
                localStorage.removeItem(STORE)
                files.forEach((f) => apiFetch(`/api/files/${f.id}`, { method: "DELETE" }).catch(() => {}))
                router.push(back)
              }}>Discard draft</Button>
              <Button onClick={() => {
                if (value.description.trim() || value.title.trim()) localStorage.setItem(STORE, JSON.stringify(value))
                router.push(back)
              }}>Save draft and leave</Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
