"use client"

import { useEffect, useMemo, useState } from "react"
import { Columns3, List, Search } from "lucide-react"

import { IdeaCard } from "@/components/idea-card"
import { Pagination, usePaged } from "@/components/pagination"
import { IdeaTable } from "@/components/idea-table"
import { PageHeader } from "@/components/page-header"
import { ViewToggle, saveView, storedView } from "@/components/view-toggle"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { apiFetch } from "@/lib/api"
import type { IdeaSummary } from "@/lib/types"
import { cn } from "@/lib/utils"

const TABS: { key: string; label: string; filter: (i: IdeaSummary) => boolean }[] = [
  { key: "mine", label: "Needs my action", filter: (i) => !!i.my_action && i.my_action !== "revise" },
  { key: "triage", label: "Triage", filter: (i) => i.status === "Submitted" },
  { key: "review", label: "Under review", filter: (i) => i.status === "Under Review" || i.status === "Needs Revision" },
  { key: "decision", label: "Decision pending", filter: (i) => i.status === "Decision Pending" },
  { key: "decided", label: "Decided", filter: (i) => ["Approved", "Rejected", "Parked"].includes(i.status) },
  { key: "all", label: "All", filter: () => true },
]
const COLUMNS = TABS.slice(1, 5)
const TONE: Record<string, string> = { triage: "bg-slate-500", review: "bg-blue-600", decision: "bg-orange-500", decided: "bg-green-600" }

export default function ReviewQueue() {
  const [ideas, setIdeas] = useState<IdeaSummary[] | null>(null)
  const [tab, setTab] = useState("mine")
  const [q, setQ] = useState("")
  const [error, setError] = useState("")
  const [view, setView] = useState<"board" | "list">(() => storedView("queue", "list", ["board", "list"] as const))

  useEffect(() => {
    const load = () => apiFetch<IdeaSummary[]>("/api/ideas").then(setIdeas).catch((e) => setError(e.message))
    load()
    const t = setInterval(load, 15000)
    return () => clearInterval(t)
  }, [])

  const matches = useMemo(() => (ideas ?? []).filter((i) => !q || `${i.id} ${i.title} ${i.department} ${i.submitter}`.toLowerCase().includes(q.toLowerCase())), [ideas, q])
  const shown = useMemo(() => {
    const t = TABS.find((x) => x.key === tab)!
    return matches.filter(t.filter).sort((a, b) => (tab === "triage" ? (b.weighted_score ?? 0) - (a.weighted_score ?? 0) : 0))
  }, [matches, tab])

  const pg = usePaged(shown, `${tab}|${q}`)
  const count = (f: (i: IdeaSummary) => boolean) => (ideas ?? []).filter(f).length
  const mineCount = count(TABS[0].filter)

  return (
    <div className="space-y-6">
      <PageHeader title="Review queue"
        sub={ideas ? (mineCount ? `${mineCount} ${mineCount === 1 ? "idea needs" : "ideas need"} your action. Highlighted cards are yours to move.` : "You're all caught up.") : "Loading…"}
        actions={<ViewToggle label="View" value={view} onChange={(v) => { setView(v); saveView("queue", v) }}
          options={[{ value: "list", label: "List", icon: List }, { value: "board", label: "Board", icon: Columns3 }]} />} />
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        {view === "list" && (
          <Tabs value={tab} onValueChange={setTab} className="min-w-0">
            <div className="no-scrollbar -mx-4 overflow-x-auto overflow-y-hidden px-4 sm:mx-0 sm:px-0">
              <TabsList>
                {TABS.map((t) => <TabsTrigger key={t.key} value={t.key}>{t.label} <span className={cn("rounded-full px-1.5 text-xs tabular-nums", t.key === "mine" && count(t.filter) ? "bg-brand text-navy font-semibold" : "text-muted-foreground")}>{count(t.filter)}</span></TabsTrigger>)}
              </TabsList>
            </div>
          </Tabs>
        )}
        <div className="relative lg:ml-auto lg:w-72">
          <Search className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2" />
          <Input placeholder="Search ideas, people, departments" aria-label="Search the queue" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" />
        </div>
      </div>

      {view === "list" ? (
        <><Card className="py-0"><IdeaTable ideas={pg.pageItems} showSubmitter showAction empty={tab === "mine" ? "You're all caught up." : "Nothing here."} /></Card>
        <Pagination page={pg.page} pages={pg.pages} total={pg.total} onPage={pg.setPage} /></>
      ) : (
        <div className="-mx-4 overflow-x-auto px-4 pb-2 sm:mx-0 sm:px-0">
          <div className="grid min-w-[880px] grid-cols-4 gap-4">
            {COLUMNS.map((c) => {
              const items = matches.filter(c.filter)
              return (
                <section key={c.key} aria-label={c.label} className="bg-muted/60 flex flex-col gap-3 rounded-2xl p-3">
                  <header className="flex items-center gap-2 px-1">
                    <span className={cn("size-2 rounded-full", TONE[c.key])} aria-hidden />
                    <h2 className="text-sm font-semibold">{c.label}</h2>
                    <span className="text-muted-foreground ml-auto text-xs tabular-nums">{items.length}</span>
                  </header>
                  {items.length ? items.map((i) => <IdeaCard key={i.id} i={i} showStatus={c.key === "review" || c.key === "decided"} compact />)
                    : <p className="text-muted-foreground rounded-xl border border-dashed px-3 py-6 text-center text-xs">Empty</p>}
                </section>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
