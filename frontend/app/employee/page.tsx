"use client"

import Link from "next/link"
import { Suspense, useEffect, useState } from "react"
import { useRouter, useSearchParams } from "next/navigation"
import { CheckCircle2, Flag, LayoutGrid, List, Plus, Scale, X, XCircle } from "lucide-react"
import { IdeaCard } from "@/components/idea-card"
import { Pagination, usePaged } from "@/components/pagination"
import { ViewToggle, saveView, storedView } from "@/components/view-toggle"

import { IdeaTable } from "@/components/idea-table"
import { PageHeader } from "@/components/page-header"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { apiFetch } from "@/lib/api"
import type { IdeaSummary } from "@/lib/types"
import { cn } from "@/lib/utils"

const GROUPS: { key: string; label: string; s: string[]; icon: React.ElementType; ring: string }[] = [
  { key: "review", label: "In review", s: ["Submitted", "Under Review", "Decision Pending"], icon: Scale, ring: "bg-muted text-navy" },
  { key: "revise", label: "Need your update", s: ["Needs Revision"], icon: Flag, ring: "bg-[#FFF4DA] text-warning" },
  { key: "approved", label: "Approved", s: ["Approved", "In Implementation", "Implemented", "Impact Verified", "Closed"], icon: CheckCircle2, ring: "bg-secondary text-[#0B5F57]" },
  { key: "closed", label: "Not progressed", s: ["Rejected", "Parked", "Withdrawn"], icon: XCircle, ring: "bg-muted text-muted-foreground" },
]

export default function MyIdeasPage() {
  return <Suspense fallback={<Skeleton className="h-40" />}><MyIdeas /></Suspense>
}

/** The contributor's own ideas. The four tiles are the filters (one control, not tiles plus tabs). */
function MyIdeas() {
  const router = useRouter()
  const params = useSearchParams()
  const [ideas, setIdeas] = useState<IdeaSummary[] | null>(null)
  const [error, setError] = useState("")
  const tab = params.get("group") ?? "all"
  const [view, setView] = useState<"cards" | "list">(() => storedView("mine", "cards", ["cards", "list"] as const))
  const setTab = (k: string) => router.replace(k === "all" ? "/employee" : `/employee?group=${k}`, { scroll: false })
  useEffect(() => {
    apiFetch<IdeaSummary[]>("/api/ideas?mine=true").then(setIdeas).catch((e) => setError(e.message))
  }, [])
  const count = (s: string[]) => ideas?.filter((i) => s.includes(i.status)).length ?? 0
  const g = GROUPS.find((x) => x.key === tab)
  const shown = (ideas ?? []).filter((i) => !g || g.s.includes(i.status))
  const pg = usePaged(shown, `${tab}|${view}`)

  return (
    <div className="space-y-6">
      <PageHeader title="My ideas" sub={ideas ? `${ideas.length} submitted. Tap a tile to filter.` : undefined}
        actions={<ViewToggle label="View" value={view} onChange={(v) => { setView(v); saveView("mine", v) }}
          options={[{ value: "cards", label: "Cards", icon: LayoutGrid }, { value: "list", label: "List", icon: List }]} />} />
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" role="group" aria-label="Filter my ideas">
        {GROUPS.map((x) => {
          const on = tab === x.key
          return (
            <button key={x.key} type="button" aria-pressed={on} onClick={() => setTab(on ? "all" : x.key)}
              className={cn("bg-card focus-visible:ring-ring flex items-start gap-3 rounded-2xl border p-4 text-left shadow-card transition-colors focus-visible:ring-2 focus-visible:outline-none sm:p-5",
                on ? "border-navy ring-navy ring-1" : "hover:bg-muted/50")}>
              <span className={cn("grid size-10 shrink-0 place-items-center rounded-lg", x.ring)}><x.icon className="size-5" /></span>
              <span className="min-w-0">
                <span className="text-muted-foreground block text-sm">{x.label}</span>
                <span className="block text-2xl font-semibold tabular-nums">{ideas ? count(x.s) : "–"}</span>
              </span>
            </button>
          )
        })}
      </div>
      {g && (
        <div className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">Showing <span className="text-foreground font-medium">{g.label.toLowerCase()}</span></span>
          <Button variant="ghost" size="sm" onClick={() => setTab("all")}><X /> Show all</Button>
        </div>
      )}
      {ideas && ideas.length > 0 && view === "cards" ? (
        shown.length ? <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{pg.pageItems.map((i) => <li key={i.id}><IdeaCard i={i} /></li>)}</ul>
          : <p className="text-muted-foreground py-12 text-center text-sm">Nothing in this group.</p>
      ) : <Card className="py-0">
        {ideas ? (
          ideas.length ? <IdeaTable ideas={pg.pageItems} showScore={false} empty="Nothing in this group." /> : (
            <div className="flex flex-col items-center gap-3 py-12 text-center">
              <p className="text-muted-foreground text-sm">You haven&apos;t submitted an idea yet.</p>
              <Button asChild size="sm"><Link href="/submit"><Plus /> Submit your first idea</Link></Button>
            </div>
          )
        ) : <Skeleton className="m-4 h-32" />}
      </Card>}
      <Pagination page={pg.page} pages={pg.pages} total={pg.total} onPage={pg.setPage} />
    </div>
  )
}
