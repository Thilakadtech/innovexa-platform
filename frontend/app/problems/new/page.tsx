"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { Suspense, useEffect, useState } from "react"
import { ArrowLeft, Check, Lightbulb, Loader2, Send, ShieldCheck, Sparkles, Target, X } from "lucide-react"

import { FileDrop } from "@/components/file-drop"
import { PageHeader } from "@/components/page-header"
import { useSession } from "@/components/use-session"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch, hasRole, type Attachment } from "@/lib/api"
import type { ProblemDetail } from "@/lib/problems"
import type { Meta } from "@/lib/types"
import { cn } from "@/lib/utils"

export default function NewProblemPage() {
  return <Suspense fallback={<Skeleton className="h-96" />}><NewProblem /></Suspense>
}

function Field({ id, label, hint, required, children }: { id: string; label: string; hint?: string; required?: boolean; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}{required && <span className="text-destructive"> *</span>}</Label>
      {children}
      {hint && <p className="text-muted-foreground text-xs">{hint}</p>}
    </div>
  )
}

function NewProblem() {
  const router = useRouter()
  const params = useSearchParams()
  const { user } = useSession()
  const thenSubmit = params.get("then") === "submit"
  const [departments, setDepartments] = useState<string[]>([])
  const [f, setF] = useState({ title: "", department: "", statement: "", affected: "", frequency: "", impact: "", evidence: "" })
  const [files, setFiles] = useState<Attachment[]>([])
  const [withIdea, setWithIdea] = useState(false)
  const [idea, setIdea] = useState({ description: "", expected_impact: "" })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const canIdea = !!user && hasRole(user, "EMP")
  useEffect(() => {
    if (!user) return
    apiFetch<Meta>("/api/meta").then((m) => {
      setDepartments(m.departments)
      setF((v) => ({ ...v, department: v.department || (m.departments.includes(user.department) ? user.department : m.departments[0] ?? "") }))
    }).catch(() => {})
  }, [user])
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value })

  const checks = [
    { label: "Name the problem", done: f.title.trim().length >= 5, required: true },
    { label: "Say what hurts", done: f.statement.trim().length >= 20, required: true },
    { label: "Add evidence it's real", done: f.evidence.trim().length >= 20, required: true },
    { label: "Who is affected", done: !!f.affected.trim() },
    { label: "How often and what it costs", done: !!(f.frequency.trim() && f.impact.trim()) },
    { label: "Attach proof (data, tickets, survey)", done: files.length > 0 },
  ]
  const ready = checks.filter((c) => c.required).every((c) => c.done) && (!withIdea || idea.description.trim().length >= 10)

  const submit = async () => {
    setBusy(true); setError("")
    try {
      const body: Record<string, unknown> = { ...f, attachment_ids: files.map((a) => a.id) }
      if (withIdea) body.idea = { description: idea.description, expected_impact: idea.expected_impact, maturity_stage: 2 }
      const d = await apiFetch<ProblemDetail>("/api/problems", { method: "POST", body: JSON.stringify(body) })
      if (d.created_idea) router.push(`/ideas/${d.created_idea}?new=1`)
      else if (thenSubmit) router.push(`/submit?problem=${d.problem.id}`)
      else router.push(`/problems/${d.problem.id}?new=1`)
    } catch (e) { setError((e as Error).message); setBusy(false) }
  }

  return (
    <div className="w-full">
      <nav aria-label="Breadcrumb" className="mb-3">
        <button type="button" onClick={() => router.back()} className="text-muted-foreground hover:text-navy inline-flex items-center gap-1 text-sm"><ArrowLeft className="size-4" /> Back</button>
      </nav>
      <PageHeader eyebrow="Step 1 of the journey" title="File a problem statement"
        sub="Describe the problem before the solution, with evidence that it is real. Anyone can then propose ideas that solve it, and the AI judges them against your problem and evidence."
        actions={<Button variant="outline" onClick={() => router.back()}><X /> Cancel</Button>} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card>
          <CardContent className="space-y-6">
            <section className="space-y-4" aria-labelledby="p-h">
              <h2 id="p-h" className="flex items-center gap-2 text-base font-semibold"><Target className="text-brand size-4" /> The problem</h2>
              <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_220px]">
                <Field id="title" label="Problem in one line" required><Input id="title" value={f.title} onChange={set("title")} maxLength={150} placeholder="e.g. Teams overwrite each other's deployments on staging" /></Field>
                <Field id="dept" label="Department">
                  <Select value={f.department} onValueChange={(v) => setF({ ...f, department: v })}>
                    <SelectTrigger id="dept" className="w-full"><SelectValue placeholder="Department" /></SelectTrigger>
                    <SelectContent>{departments.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
                  </Select>
                </Field>
              </div>
              <Field id="statement" label="What hurts?" required hint="What goes wrong, where and when. No solution yet.">
                <Textarea id="statement" rows={4} value={f.statement} onChange={set("statement")} placeholder="Describe the problem as you see it today" />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field id="affected" label="Who is affected?"><Textarea id="affected" rows={2} value={f.affected} onChange={set("affected")} placeholder="Teams, roles, customers, roughly how many" /></Field>
                <Field id="frequency" label="How often does it happen?"><Input id="frequency" value={f.frequency} onChange={set("frequency")} placeholder="e.g. Twice a week" /></Field>
              </div>
              <Field id="impact" label="What does it cost today?" hint="Time, money, quality, customers or risk. Numbers help, but only ones you know.">
                <Textarea id="impact" rows={2} value={f.impact} onChange={set("impact")} />
              </Field>
            </section>
            <section className="space-y-3 rounded-xl border border-dashed p-4" aria-labelledby="e-h">
              <h2 id="e-h" className="flex items-center gap-2 text-base font-semibold"><ShieldCheck className="text-teal size-4" /> Evidence that it&apos;s real <span className="text-destructive">*</span></h2>
              <Field id="evidence" label="What shows this problem exists?" required hint="What you saw, data, ticket counts, complaints, survey results. A reviewer or your manager can later validate it.">
                <Textarea id="evidence" rows={3} value={f.evidence} onChange={set("evidence")} placeholder="e.g. Jira shows 26 'staging overwritten' incidents in the last 90 days" />
              </Field>
              <FileDrop purpose="problem" files={files} onChange={(list) => setFiles(list)} compact hint="Optional proof: reports, exports, screenshots as PDF, survey results. Up to 10 MB each." />
            </section>
            {canIdea && (
              <section className="space-y-3" aria-labelledby="i-h">
                <label className="flex cursor-pointer items-start gap-3">
                  <Checkbox checked={withIdea} onCheckedChange={(v) => setWithIdea(!!v)} className="mt-0.5" aria-labelledby="i-h" />
                  <span><span id="i-h" className="flex items-center gap-2 text-sm font-semibold"><Lightbulb className="text-brand size-4" /> I also have an idea to solve it</span>
                    <span className="text-muted-foreground block text-xs">Optional. It is submitted with the problem and linked to it. Others can still add their ideas.</span></span>
                </label>
                {withIdea && (
                  <div className="space-y-4 pl-7">
                    <Field id="idea" label="Your idea" required><Textarea id="idea" rows={3} value={idea.description} onChange={(e) => setIdea({ ...idea, description: e.target.value })} placeholder="What would you do about it?" /></Field>
                    <Field id="iimpact" label="What would it change?"><Textarea id="iimpact" rows={2} value={idea.expected_impact} onChange={(e) => setIdea({ ...idea, expected_impact: e.target.value })} /></Field>
                    <p className="text-muted-foreground text-xs">You can add detail, documents and a team later from the idea page.</p>
                  </div>
                )}
              </section>
            )}
          </CardContent>
        </Card>
        <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
          <Card className="gap-4">
            <CardContent className="space-y-4">
              <h2 className="text-sm font-semibold">Problem strength</h2>
              <ul className="space-y-2">
                {checks.map((c) => (
                  <li key={c.label} className="flex items-center gap-2.5 text-sm">
                    <span className={cn("grid size-5 shrink-0 place-items-center rounded-full border", c.done ? "bg-teal border-teal text-white" : "border-input")}>{c.done && <Check className="size-3" />}</span>
                    <span className={c.done ? "text-muted-foreground" : ""}>{c.label}{c.required && !c.done && <span className="text-destructive"> *</span>}</span>
                  </li>
                ))}
              </ul>
              {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
              <Button size="lg" className="w-full" onClick={submit} disabled={!ready || busy}>
                {busy ? <Loader2 className="animate-spin" /> : <Send />} {busy ? "Filing…" : withIdea ? "File problem and idea" : "File problem"}
              </Button>
              <p className="text-muted-foreground flex gap-2 text-xs"><Sparkles className="text-brand size-4 shrink-0" /> The AI checks clarity, severity, evidence and the value to the company of solving it. People validate it; the AI never does.</p>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  )
}
