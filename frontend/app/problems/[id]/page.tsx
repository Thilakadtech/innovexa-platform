"use client"

import Link from "next/link"
import { useParams, useSearchParams } from "next/navigation"
import { useCallback, useEffect, useState } from "react"
import { ArrowLeft, CheckCircle2, History, Lightbulb, Paperclip, PartyPopper, ShieldCheck, Sparkles, Target, ThumbsUp, UserCheck, Users } from "lucide-react"

import { FileList } from "@/components/file-drop"
import { RecordValidation } from "@/components/idea/assessment-sections"
import { SeverityBadge, ValidationBadge, ValueBadge } from "@/components/problem/badges"
import { StatusBadge } from "@/components/status-badge"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { apiFetch } from "@/lib/api"
import { fmtDate, scoreTone } from "@/lib/format"
import { CLARITY_LABEL, EVIDENCE_LABEL, type ProblemDetail } from "@/lib/problems"
import { cn } from "@/lib/utils"

export default function ProblemPage() {
  const { id } = useParams<{ id: string }>()
  const fresh = useSearchParams().get("new") === "1"
  const [d, setD] = useState<ProblemDetail | null>(null)
  const [error, setError] = useState("")
  const load = useCallback(() => { apiFetch<ProblemDetail>(`/api/problems/${id}`).then(setD).catch((e) => setError(e.message)) }, [id])
  useEffect(() => { load() }, [load])
  // The live AI check finishes in the background a few seconds after filing.
  useEffect(() => {
    if (!fresh) return
    const t = setTimeout(load, 6000)
    return () => clearTimeout(t)
  }, [fresh, load])

  if (error) return <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>
  if (!d) return <Skeleton className="h-96" />
  const p = d.problem
  const c = p.ai_check
  const support = async () => {
    const r = await apiFetch<{ supporters: number; i_support: boolean }>(`/api/problems/${p.id}/support`, { method: "POST" })
    setD({ ...d, problem: { ...p, supporters: r.supporters, i_support: r.i_support } })
  }
  const setStatus = async (status: string) => setD(await apiFetch<ProblemDetail>(`/api/problems/${p.id}/status`, { method: "POST", body: JSON.stringify({ status }) }))

  return (
    <div className="w-full">
      <nav aria-label="Breadcrumb" className="mb-3">
        <Link href="/problems" className="text-muted-foreground hover:text-navy inline-flex items-center gap-1 text-sm"><ArrowLeft className="size-4" /> Problem statements</Link>
      </nav>
      {fresh && (
        <Alert className="mb-4 border-emerald-200 bg-emerald-50">
          <PartyPopper className="size-4" />
          <AlertTitle>Problem filed</AlertTitle>
          <AlertDescription>Colleagues can now say they have it too and propose ideas. Your manager or a reviewer can validate it.</AlertDescription>
        </Alert>
      )}
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="text-brand mb-1 text-xs font-semibold tracking-wider uppercase">{p.id} · {p.department}</div>
          <h1 className="text-[26px] leading-tight font-semibold sm:text-[30px]">{p.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <ValidationBadge status={p.validation_status} />
            <SeverityBadge level={c?.severity} /><ValueBadge level={c?.value_level} />
            {p.status !== "open" && <Badge variant="outline" className="uppercase">{p.status}</Badge>}
            <span className="text-muted-foreground text-sm">Filed by {p.submitter}, {fmtDate(p.created_at)}</span>
          </div>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          {d.can_support && <Button variant={p.i_support ? "secondary" : "outline"} onClick={support} aria-pressed={p.i_support}><ThumbsUp /> {p.i_support ? "You have this too" : "Me too"} · {p.supporters}</Button>}
          {d.can_propose && p.status !== "closed" && <Button asChild><Link href={`/submit?problem=${p.id}`}><Lightbulb /> Propose an idea</Link></Button>}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-5">
          <Card className="gap-0 py-0">
            <CardContent className="space-y-5 p-5 sm:p-6">
              <p className="text-[15px] leading-relaxed whitespace-pre-wrap">{p.statement}</p>
              <dl className="grid gap-4 sm:grid-cols-3">
                {([["Who is affected", p.affected], ["How often", p.frequency], ["What it costs today", p.impact]] as const).map(([k, v]) => (
                  <div key={k} className="rounded-xl border p-4">
                    <dt className="text-muted-foreground text-sm font-medium">{k}</dt>
                    <dd className={cn("mt-1 text-sm whitespace-pre-wrap", !v && "text-muted-foreground italic")}>{v || "Not stated"}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>

          <Card className="gap-3 py-5">
            <CardHeader className="px-5 sm:px-6">
              <CardTitle className="flex items-center gap-2 text-base"><ShieldCheck className="text-teal size-4" /> Evidence</CardTitle>
              <CardDescription>Supplied by {p.submitter}. It counts as the filer&apos;s claim until an authorised person validates the problem.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 px-5 sm:px-6">
              <p className="bg-muted/50 rounded-lg px-3 py-2 text-sm whitespace-pre-wrap">{p.evidence}</p>
              {d.attachments.length > 0 && <div><div className="text-muted-foreground mb-1 flex items-center gap-1 text-xs font-medium"><Paperclip className="size-3" /> Files</div><FileList files={d.attachments} /></div>}
            </CardContent>
          </Card>

          <Card className="gap-3 py-5">
            <CardHeader className="px-5 sm:px-6">
              <CardTitle className="flex items-center gap-2 text-base"><Lightbulb className="text-brand size-4" /> Ideas for this problem <span className="text-muted-foreground text-sm font-normal">({d.ideas.length})</span></CardTitle>
              <CardDescription>Each idea is assessed against this problem and its evidence, for the value it brings the company.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 px-5 sm:px-6">
              {d.ideas.map((i) => (
                <Link key={i.id} href={`/ideas/${i.id}`} className="hover:bg-muted/40 flex items-start gap-3 rounded-xl border p-3 transition-colors">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{i.title}</span><StatusBadge status={i.status} /></div>
                    <div className="text-muted-foreground text-xs">{i.id} · {i.submitter} · {fmtDate(i.created_at)}</div>
                    {i.value_summary && <p className="mt-1 line-clamp-2 text-sm">{i.value_summary}</p>}
                  </div>
                  {i.weighted_score != null && <span className={cn("rounded-lg px-2 py-1 text-sm font-semibold tabular-nums", scoreTone(i.weighted_score))}>{Math.round(i.weighted_score)}</span>}
                </Link>
              ))}
              {d.ideas.length === 0 && <p className="text-muted-foreground rounded-xl border border-dashed p-4 text-sm">No ideas yet. {d.can_propose && "Be the first to propose one."}</p>}
              {d.hidden_ideas > 0 && <p className="text-muted-foreground text-xs">{d.hidden_ideas} more sensitive idea{d.hidden_ideas === 1 ? " is" : "s are"} linked and visible only to authorised people.</p>}
              {d.can_propose && p.status !== "closed" && <Button asChild variant="outline" size="sm"><Link href={`/submit?problem=${p.id}`}><Lightbulb /> Propose an idea</Link></Button>}
            </CardContent>
          </Card>

          <Card className="gap-3 py-5">
            <CardHeader className="px-5 sm:px-6"><CardTitle className="flex items-center gap-2 text-base"><History className="size-4" /> History</CardTitle></CardHeader>
            <CardContent className="px-5 sm:px-6">
              <ol className="space-y-2 text-sm">
                {d.history.slice().reverse().map((h) => (
                  <li key={h.id} className="flex gap-2"><span className="text-muted-foreground w-24 shrink-0 text-xs">{fmtDate(h.created_at)}</span>
                    <span><span className="font-medium">{h.actor}</span> {h.note ?? (h.to_status ? `marked it ${h.to_status}` : h.kind.replace("_", " "))}</span></li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>

        <aside className="space-y-5">
          <Card className="gap-3 py-5">
            <CardHeader className="px-5"><CardTitle className="flex items-center gap-2 text-base"><UserCheck className="size-4" /> Validation</CardTitle>
              <CardDescription>Only a reviewer, specialist, department head, leadership or the filer&apos;s manager can validate. Never the filer, never the AI.</CardDescription></CardHeader>
            <CardContent className="space-y-3 px-5">
              <ValidationBadge status={p.validation_status} />
              {d.validations.length === 0 && <p className="text-muted-foreground text-sm">Nobody has validated this problem yet.</p>}
              {d.validations.map((v) => (
                <div key={v.id} className="flex gap-2 text-sm">
                  <CheckCircle2 className="text-success mt-0.5 size-4 shrink-0" />
                  <span><span className="font-medium">{v.status.replace("_", " ")}</span> · {v.actor_name} ({v.source.replace("_", " ")}), {fmtDate(v.created_at)}: <span className="text-muted-foreground">{v.note}</span></span>
                </div>
              ))}
              {d.can_validate && <RecordValidation ideaId={p.id} endpoint={`/api/problems/${p.id}/validation`} subject="problem" onDone={load} />}
            </CardContent>
          </Card>

          <Card className="gap-3 py-5">
            <CardHeader className="px-5"><CardTitle className="flex items-center gap-2 text-base"><Sparkles className="text-brand size-4" /> AI check</CardTitle>
              <CardDescription>{c ? `By ${c.by}. Advisory: it never validates the problem.` : "Running…"}</CardDescription></CardHeader>
            {c && (
              <CardContent className="space-y-3 px-5 text-sm">
                <dl className="grid grid-cols-2 gap-2">
                  <div className="rounded-lg border p-2"><dt className="text-muted-foreground text-xs">Clarity</dt><dd className="font-medium">{CLARITY_LABEL[c.clarity] ?? c.clarity}</dd></div>
                  <div className="rounded-lg border p-2"><dt className="text-muted-foreground text-xs">Severity</dt><dd className="font-medium capitalize">{c.severity}</dd></div>
                  <div className="rounded-lg border p-2"><dt className="text-muted-foreground text-xs">Evidence</dt><dd className="font-medium">{EVIDENCE_LABEL[c.evidence_strength] ?? c.evidence_strength}</dd></div>
                  <div className="rounded-lg border p-2"><dt className="text-muted-foreground text-xs">Value to solve</dt><dd className="font-medium capitalize">{c.value_level}</dd></div>
                </dl>
                {c.value_to_company && <div><div className="text-muted-foreground text-xs font-semibold uppercase">Value to the company</div><p>{c.value_to_company}</p></div>}
                {c.related_priorities.length > 0 && <div className="flex flex-wrap gap-1">{c.related_priorities.map((r) => <Badge key={r} variant="secondary">{r}</Badge>)}</div>}
                {c.missing.length > 0 && <div><div className="text-muted-foreground text-xs font-semibold uppercase">Missing</div><ul className="list-disc space-y-0.5 pl-4">{c.missing.map((m) => <li key={m}>{m}</li>)}</ul></div>}
                {c.questions.length > 0 && <div><div className="text-muted-foreground text-xs font-semibold uppercase">Questions to sharpen it</div><ul className="list-disc space-y-0.5 pl-4">{c.questions.map((m) => <li key={m}>{m}</li>)}</ul></div>}
                {c.suggested_validator && <p className="text-muted-foreground text-xs">Suggested validator: {c.suggested_validator}</p>}
                {c.note && <p className="text-muted-foreground text-xs">{c.note}</p>}
              </CardContent>
            )}
          </Card>

          <Card className="gap-3 py-5">
            <CardContent className="space-y-2 px-5 text-sm">
              <div className="flex items-center gap-2"><Users className="size-4" /> {p.supporters} colleague{p.supporters === 1 ? "" : "s"} also have this problem</div>
              <div className="flex items-center gap-2"><Target className="size-4" /> {d.visibility === "department" ? `Visible to ${p.department} and leadership` : "Visible to the whole company"}</div>
              {(d.is_filer || d.can_validate) && (
                <div className="flex flex-wrap gap-2 pt-2">
                  {p.status === "open" ? <>
                    <Button size="sm" variant="outline" onClick={() => setStatus("solved")}>Mark solved</Button>
                    <Button size="sm" variant="ghost" onClick={() => setStatus("closed")}>Close</Button>
                  </> : <Button size="sm" variant="outline" onClick={() => setStatus("open")}>Reopen</Button>}
                </div>
              )}
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  )
}
