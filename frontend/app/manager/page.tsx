"use client"

import { useEffect, useMemo, useState } from "react"

import { IdeaTable } from "@/components/idea-table"
import { useSession } from "@/components/use-session"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { apiFetch } from "@/lib/api"
import { inr, providerLabel } from "@/lib/format"
import type { IdeaSummary, Meta } from "@/lib/types"

const TABS: { key: string; label: string; filter: (i: IdeaSummary) => boolean }[] = [
  { key: "mine", label: "Needs my action", filter: (i) => !!i.my_action && i.my_action !== "revise" },
  { key: "triage", label: "Triage", filter: (i) => i.status === "Submitted" },
  { key: "review", label: "Under review", filter: (i) => i.status === "Under Review" || i.status === "Needs Revision" },
  { key: "decision", label: "Decision pending", filter: (i) => i.status === "Decision Pending" },
  { key: "decided", label: "Decided", filter: (i) => ["Approved", "Rejected", "Parked"].includes(i.status) },
  { key: "all", label: "All", filter: () => true },
]

export default function ReviewQueue() {
  const { user } = useSession()
  const [ideas, setIdeas] = useState<IdeaSummary[]>([])
  const [meta, setMeta] = useState<Meta | null>(null)
  const [tab, setTab] = useState("mine")
  const [q, setQ] = useState("")
  const [error, setError] = useState("")

  useEffect(() => {
    const load = () => apiFetch<IdeaSummary[]>("/api/ideas").then(setIdeas).catch((e) => setError(e.message))
    load()
    apiFetch<Meta>("/api/meta").then(setMeta).catch(() => {})
    const t = setInterval(load, 5000)
    return () => clearInterval(t)
  }, [])

  const shown = useMemo(() => {
    const t = TABS.find((x) => x.key === tab)!
    return ideas
      .filter(t.filter)
      .filter((i) => !q || `${i.id} ${i.title} ${i.department} ${i.submitter}`.toLowerCase().includes(q.toLowerCase()))
      .sort((a, b) => (tab === "triage" ? (b.weighted_score ?? 0) - (a.weighted_score ?? 0) : 0))
  }, [ideas, tab, q])

  const count = (f: (i: IdeaSummary) => boolean) => ideas.filter(f).length
  const engine = meta?.ai.providers.find((p) => p.name === meta.ai.resolved_provider)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Review queue</h1>
        <p className="text-muted-foreground text-sm">
          {user?.name}: ideas waiting on your role come first. The AI prepares evidence; people decide.
          {engine && <> Evaluating with <span className="font-medium">{providerLabel(engine.name, meta?.ai.default_model ?? engine.default_model)}</span>.</>}
          {meta && <> Approval policy v{meta.policy.version}: department heads approve up to {inr(meta.policy.threshold_inr)}.</>}
        </p>
      </div>
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      <div className="grid gap-4 sm:grid-cols-4">
        {TABS.slice(0, 4).map((t) => (
          <Card key={t.key} className="cursor-pointer gap-1 py-4" onClick={() => setTab(t.key)}>
            <CardHeader className="px-4"><CardDescription>{t.label}</CardDescription></CardHeader>
            <CardContent className="px-4 text-2xl font-semibold">{count(t.filter)}</CardContent>
          </Card>
        ))}
      </div>
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>Ideas</CardTitle>
          <div className="flex flex-wrap items-center gap-3">
            <Tabs value={tab} onValueChange={setTab}>
              <TabsList>
                {TABS.map((t) => <TabsTrigger key={t.key} value={t.key}>{t.label} <span className="text-muted-foreground text-xs">{count(t.filter)}</span></TabsTrigger>)}
              </TabsList>
            </Tabs>
            <Input placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} className="w-48" />
          </div>
        </CardHeader>
        <CardContent><IdeaTable ideas={shown} showSubmitter showAction /></CardContent>
      </Card>
    </div>
  )
}
