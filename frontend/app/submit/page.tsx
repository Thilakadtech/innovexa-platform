"use client"

import { useRouter } from "next/navigation"
import { useState } from "react"
import { Loader2, Send, Sparkles, Undo2 } from "lucide-react"

import { FileDrop } from "@/components/file-drop"
import { EMPTY_IDEA, IdeaForm, ideaPayload, ideaValid, type IdeaFields } from "@/components/idea/idea-form"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { PageHeader } from "@/components/page-header"
import { Card, CardContent, CardFooter } from "@/components/ui/card"
import { apiFetch, type Attachment } from "@/lib/api"
import type { IdeaDetail, IdeaDetails } from "@/lib/types"

interface Draft {
  title: string; description: string; expected_impact: string; problem: string; solution: string
  affected_people: string; evidence: string; summary: string
}
interface DraftResult { draft: Draft; by: string; ai: boolean; note: string | null }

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

export default function SubmitPage() {
  const router = useRouter()
  const [value, setValue] = useState<IdeaFields>(EMPTY_IDEA)
  const [files, setFiles] = useState<Attachment[]>([])
  const [busy, setBusy] = useState(false)
  const [drafting, setDrafting] = useState(false)
  const [filled, setFilled] = useState<{ by: string; ai: boolean; note: string | null; before: IdeaFields } | null>(null)
  const [error, setError] = useState("")
  const [formKey, setFormKey] = useState(0)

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
      router.push(`/ideas/${d.idea.id}?new=1`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Submit an idea" sub="Write it in your own words, or start from a document and let AI draft it." />
      <Card>
        <CardContent className="space-y-6">
          <section aria-labelledby="docs-h" className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h2 id="docs-h" className="text-sm font-semibold">Supporting documents <span className="text-muted-foreground font-normal">(optional)</span></h2>
              {files.length > 0 && !drafting && (
                <Button type="button" variant="ghost" size="sm" onClick={() => summarise(files)}><Sparkles /> Summarise again</Button>
              )}
            </div>
            <FileDrop purpose="idea" files={files} compact
              hint="AI reads them and fills the form. PDF, Word, PowerPoint, Excel or text, up to 10 MB."
              onChange={(list, added) => { setFiles(list); if (added.length) summarise(list) }} />
            {drafting && <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm"><Loader2 className="size-4 animate-spin" /> Summarising your documents…</p>}
            {filled && !drafting && (
              <div role="status" className="bg-accent flex flex-wrap items-center gap-2 rounded-lg px-3 py-2 text-sm">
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
        <CardFooter className="flex-col items-stretch gap-3 border-t pt-6 sm:flex-row sm:items-center sm:justify-between">
          <span className="text-muted-foreground flex items-center gap-1.5 text-xs"><Sparkles className="size-3.5" /> Your original words and files are always kept.</span>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <Button size="lg" onClick={submit} disabled={!ideaValid(value) || busy || drafting}><Send /> {busy ? "Submitting…" : "Submit idea"}</Button>
        </CardFooter>
      </Card>
    </div>
  )
}
