"use client"

import { useEffect, useRef, useState } from "react"
import { AlertTriangle, Download, Eye, FileText, Loader2, Paperclip, UploadCloud, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { apiBlob, apiDownload, apiFetch, uploadFile, type Attachment } from "@/lib/api"
import { cn } from "@/lib/utils"

export const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.txt,.md,.csv"
const MAX = 10 * 1024 * 1024

export function fileSize(n: number) {
  return n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${Math.round(n / 1024)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`
}

/** List with View and Download (idea detail, company documents). */
export function FileList({ files, onRemove }: { files: Attachment[]; onRemove?: (a: Attachment) => void }) {
  const [viewing, setViewing] = useState<Attachment | null>(null)
  const [error, setError] = useState("")
  if (!files.length) return null
  const download = (f: Attachment) => {
    setError("")
    apiDownload(`/api/files/${f.id}`, f.filename).catch((e) => setError(e instanceof Error ? e.message : "Download failed"))
  }
  return (
    <>
      <ul className="space-y-1.5">
        {files.map((f) => (
          <li key={f.id} className="bg-card flex items-center gap-3 rounded-lg border px-3 py-2">
            <FileText className="text-muted-foreground size-4 shrink-0" aria-hidden />
            <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setViewing(f)} title={`View ${f.filename}`}>
              <div className="truncate text-sm font-medium hover:underline">{f.filename}</div>
              <div className={cn("text-xs", f.note ? "text-warning" : "text-muted-foreground")}>
                {fileSize(f.size)}{f.uploaded_by ? ` · ${f.uploaded_by}` : ""}{f.note ? ` · ${f.note}` : ""}
              </div>
            </button>
            <Button type="button" variant="ghost" size="icon" className="size-8" aria-label={`View ${f.filename}`} title="View"
              onClick={() => setViewing(f)}><Eye /></Button>
            <Button type="button" variant="ghost" size="icon" className="size-8" aria-label={`Download ${f.filename}`} title="Download"
              onClick={() => download(f)}><Download /></Button>
            {onRemove && (
              <Button type="button" variant="ghost" size="icon" className="size-8" aria-label={`Remove ${f.filename}`} onClick={() => onRemove(f)}><X /></Button>
            )}
          </li>
        ))}
      </ul>
      {error && <p role="alert" className="text-destructive mt-1 text-xs">{error}</p>}
      {viewing && <FilePreview file={viewing} onClose={() => setViewing(null)} onDownload={() => download(viewing)} />}
    </>
  )
}

/** In-app viewer: PDFs are shown as they are; other documents as their extracted text. */
export function FilePreview({ file, onClose, onDownload }: { file: Attachment; onClose: () => void; onDownload: () => void }) {
  const isPdf = file.filename.toLowerCase().endsWith(".pdf")
  const [url, setUrl] = useState<string | null>(null)
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState("")
  useEffect(() => {
    let revoke: string | null = null
    if (isPdf) {
      apiBlob(`/api/files/${file.id}?inline=true`)
        .then((b) => { revoke = URL.createObjectURL(new Blob([b], { type: "application/pdf" })); setUrl(revoke) })
        .catch((e) => setError(e instanceof Error ? e.message : "Could not open the file"))
    } else {
      apiFetch<{ text: string }>(`/api/files/${file.id}/text`).then((r) => setText(r.text))
        .catch((e) => setError(e instanceof Error ? e.message : "Could not open the file"))
    }
    return () => { if (revoke) URL.revokeObjectURL(revoke) }
  }, [file.id, isPdf])
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="flex h-[88vh] max-w-[min(1100px,96vw)] flex-col gap-3 sm:max-w-[min(1100px,96vw)]">
        <DialogHeader>
          <DialogTitle className="truncate pr-8">{file.filename}</DialogTitle>
          <DialogDescription>{fileSize(file.size)}{file.uploaded_by ? ` · uploaded by ${file.uploaded_by}` : ""}{!isPdf ? " · text preview (download for the original layout)" : ""}</DialogDescription>
        </DialogHeader>
        <div className="bg-muted/40 min-h-0 flex-1 overflow-hidden rounded-lg border">
          {error ? <p role="alert" className="text-destructive p-4 text-sm">{error}</p>
            : isPdf ? (url ? <iframe src={url} title={file.filename} className="h-full w-full bg-white" /> : <Loading />)
            : text === null ? <Loading />
            : text.trim() ? <pre className="h-full overflow-auto p-4 text-sm leading-relaxed whitespace-pre-wrap">{text}</pre>
            : <p className="text-muted-foreground p-4 text-sm">No readable text in this file{file.note ? ` (${file.note})` : ""}. Download it to open the original.</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Close</Button>
          <Button onClick={onDownload}><Download /> Download</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Loading() {
  return <div className="text-muted-foreground flex h-full items-center justify-center gap-2 text-sm"><Loader2 className="size-4 animate-spin" /> Opening…</div>
}

/** Drag-and-drop or browse. Uploads straight away; the parent keeps the list. */
export function FileDrop({ purpose, files, onChange, hint, compact = false }: {
  purpose: "idea" | "company" | "problem"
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
