"use client"

import { useEffect, useMemo, useState } from "react"

import { IdeaTable } from "@/components/idea-table"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Search } from "lucide-react"

import { PageHeader } from "@/components/page-header"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { apiFetch } from "@/lib/api"
import type { IdeaSummary } from "@/lib/types"

const TABS: { key: string; label: string; filter: (i: IdeaSummary) => boolean }[] = [
  { key: "mine", label: "Needs my action", filter: (i) => !!i.my_action && i.my_action !== "revise" },
  { key: "triage", label: "Triage", filter: (i) => i.status === "Submitted" },
  { key: "review", label: "Under review", filter: (i) => i.status === "Under Review" || i.status === "Needs Revision" },
  { key: "decision", label: "Decision pending", filter: (i) => i.status === "Decision Pending" },
  { key: "decided", label: "Decided", filter: (i) => ["Approved", "Rejected", "Parked"].includes(i.status) },
  { key: "all", label: "All", filter: () => true },
]

export default function ReviewQueue() {
  const [ideas, setIdeas] = useState<IdeaSummary[]>([])
  const [tab, setTab] = useState("mine")
  const [q, setQ] = useState("")
  const [error, setError] = useState("")

  useEffect(() => {
    const load = () => apiFetch<IdeaSummary[]>("/api/ideas").then(setIdeas).catch((e) => setError(e.message))
    load()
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
  const mineCount = count(TABS[0].filter)

  return (
    <div className="space-y-6">
      <PageHeader title="Review queue" sub={ideas.length ? (mineCount ? `${mineCount} ${mineCount === 1 ? "idea needs" : "ideas need"} your action.` : "You're all caught up.") : undefined} />
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
        <Tabs value={tab} onValueChange={setTab} className="min-w-0">
          <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
            <TabsList>
              {TABS.map((t) => <TabsTrigger key={t.key} value={t.key}>{t.label} <span className={`rounded-full px-1.5 text-xs tabular-nums ${t.key === "mine" && count(t.filter) ? "bg-brand text-navy font-semibold" : "text-muted-foreground"}`}>{count(t.filter)}</span></TabsTrigger>)}
            </TabsList>
          </div>
        </Tabs>
        <div className="relative lg:ml-auto lg:w-64">
          <Search className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2" />
          <Input placeholder="Search" aria-label="Search the queue" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" />
        </div>
      </div>
      <Card className="py-0"><IdeaTable ideas={shown} showSubmitter showAction empty={tab === "mine" ? "You're all caught up." : "Nothing here."} /></Card>
    </div>
  )
}
