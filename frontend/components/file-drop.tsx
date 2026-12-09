"use client"

import { useRef, useState } from "react"
import { AlertTriangle, Download, FileText, Loader2, Paperclip, UploadCloud, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import { apiDownload, apiFetch, uploadFile, type Attachment } from "@/lib/api"
import { cn } from "@/lib/utils"

export const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.txt,.md,.csv"
const MAX = 10 * 1024 * 1024

export function fileSize(n: number) {
  return n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${Math.round(n / 1024)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`
}

/** Read-only list with downloads (idea detail, company documents). */
export function FileList({ files, onRemove }: { files: Attachment[]; onRemove?: (a: Attachment) => void }) {
  if (!files.length) return null
  return (
    <ul className="space-y-1.5">
      {files.map((f) => (
        <li key={f.id} className="bg-card flex items-center gap-3 rounded-lg border px-3 py-2">
          <FileText className="text-muted-foreground size-4 shrink-0" aria-hidden />
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium">{f.filename}</div>
            <div className={cn("text-xs", f.note ? "text-warning" : "text-muted-foreground")}>
              {fileSize(f.size)}{f.note ? ` · ${f.note}` : ""}
            </div>
          </div>
          <Button type="button" variant="ghost" size="icon" className="size-8" aria-label={`Download ${f.filename}`}
            onClick={() => apiDownload(`/api/files/${f.id}`, f.filename)}><Download /></Button>
          {onRemove && (
            <Button type="button" variant="ghost" size="icon" className="size-8" aria-label={`Remove ${f.filename}`} onClick={() => onRemove(f)}><X /></Button>
          )}
        </li>
      ))}
    </ul>
  )
}

/** Drag-and-drop or browse. Uploads straight away; the parent keeps the list. */
export function FileDrop({ purpose, files, onChange, hint, compact = false }: {
  purpose: "idea" | "company"
  files: Attachment[]
  onChange: (files: Attachment[], added: Attachment[]) => void
  hint?: string
  compact?: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState<string[]>([])
  const [errors, setErrors] = useState<string[]>([])

  const add = async (list: FileList | null) => {
    if (!list?.length) return
    const picked = Array.from(list).slice(0, Math.max(0, 10 - files.length))
    setErrors([])
    setBusy(picked.map((f) => f.name))
    const added: Attachment[] = []
    const errs: string[] = []
    for (const f of picked) {
      if (f.size > MAX) { errs.push(`${f.name}: larger than 10 MB`); continue }
      try { added.push(await uploadFile(f, purpose)) } catch (e) { errs.push(`${f.name}: ${(e as Error).message}`) }
    }
    setBusy([])
    setErrors(errs)
    if (added.length) onChange([...files, ...added], added)
    if (input.current) input.current.value = ""
  }
  const remove = async (a: Attachment) => {
    try { await apiFetch(`/api/files/${a.id}`, { method: "DELETE" }) } catch { /* already gone */ }
    onChange(files.filter((x) => x.id !== a.id), [])
  }

  return (
    <div className="space-y-2">
      <div
        onDragOver={(e) => { e.preventDefault(); setOver(true) }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files) }}
        className={cn("flex items-center gap-3 rounded-xl border border-dashed p-4 transition-colors",
          compact ? "flex-row" : "flex-col text-center sm:py-6", over ? "border-brand bg-accent" : "bg-muted/30")}
      >
        {busy.length ? <Loader2 className="text-brand size-6 animate-spin" aria-hidden />
          : compact ? <Paperclip className="text-muted-foreground size-5" aria-hidden /> : <UploadCloud className="text-muted-foreground size-7" aria-hidden />}
        <div className={cn("min-w-0 text-sm", compact && "flex-1")}>
          {busy.length ? <span role="status">Reading {busy.join(", ")}…</span> : (
            <><span className="font-medium">Drop files here</span> <span className="text-muted-foreground">or</span>{" "}
              <button type="button" className="text-navy font-medium underline underline-offset-2" onClick={() => input.current?.click()}>browse</button>
              <div className="text-muted-foreground text-xs">{hint ?? "PDF, Word, PowerPoint, Excel or text · up to 10 MB each"}</div></>
          )}
        </div>
        <input ref={input} type="file" multiple accept={ACCEPT} className="sr-only" aria-label="Choose files"
          onChange={(e) => add(e.target.files)} />
      </div>
      {errors.map((e) => <p key={e} role="alert" className="text-destructive flex items-center gap-1.5 text-xs"><AlertTriangle className="size-3.5" />{e}</p>)}
      <FileList files={files} onRemove={remove} />
    </div>
  )
}
