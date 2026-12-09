"use client"

import { Suspense, useEffect, useMemo, useState } from "react"
import { useSearchParams } from "next/navigation"

import { IdeaTable } from "@/components/idea-table"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { LayoutGrid, List, Search, X } from "lucide-react"
import { IdeaCard } from "@/components/idea-card"
import { Pagination, usePaged } from "@/components/pagination"
import { ViewToggle, saveView, storedView } from "@/components/view-toggle"
import { Button } from "@/components/ui/button"

import { PageHeader } from "@/components/page-header"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { apiFetch } from "@/lib/api"
import type { IdeaSummary, Meta } from "@/lib/types"

/** Idea hub: search across every idea this user is permitted to see (PRD FR-14). */
export default function ExploreIdeasPage() {
  return <Suspense fallback={<p className="text-muted-foreground text-sm">Loading…</p>}><ExploreIdeas /></Suspense>
}

function ExploreIdeas() {
  const params = useSearchParams()
  const [ideas, setIdeas] = useState<IdeaSummary[]>([])
  const [meta, setMeta] = useState<Meta | null>(null)
  const [q, setQ] = useState("")
  const [status, setStatus] = useState(params.get("status") ?? "all")
  const [dept, setDept] = useState("all")
  const [kind, setKind] = useState(params.get("type") ?? "all")
  const [error, setError] = useState("")
  const [sort, setSort] = useState("new")
  const [view, setView] = useState<"cards" | "list">(() => storedView("explore", "cards", ["cards", "list"] as const))

  useEffect(() => {
    apiFetch<Meta>("/api/meta").then(setMeta).catch(() => {})
  }, [])
  useEffect(() => {
    const t = setTimeout(() => {
      const p = new URLSearchParams()
      if (q.trim()) p.set("q", q.trim())
      if (status !== "all") p.set("status", status)
      if (dept !== "all") p.set("department", dept)
      if (kind !== "all") p.set("idea_type", kind)
      apiFetch<IdeaSummary[]>(`/api/ideas?${p}`).then(setIdeas).catch((e) => setError(e.message))
    }, 250)
    return () => clearTimeout(t)
  }, [q, status, dept, kind])
  const shown = useMemo(() => {
    const r = [...ideas]
    if (sort === "score") r.sort((a, b) => (b.weighted_score ?? -1) - (a.weighted_score ?? -1))
    if (sort === "updated") r.sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    return r
  }, [ideas, sort])
  const filtered = q.trim() !== "" || status !== "all" || dept !== "all" || kind !== "all"
  const pg = usePaged(shown, `${q}|${status}|${dept}|${kind}|${sort}|${view}`)
  const clear = () => { setQ(""); setStatus("all"); setDept("all"); setKind("all") }

  return (
    <div className="space-y-6">
      <PageHeader title="Explore ideas" sub="Build on what colleagues have shared. Search, filter, then open any idea to comment or back it."
        actions={<ViewToggle label="View" value={view} onChange={(v) => { setView(v); saveView("explore", v) }}
          options={[{ value: "cards", label: "Cards", icon: LayoutGrid }, { value: "list", label: "List", icon: List }]} />} />
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
        <div className="relative flex-1 lg:max-w-sm">
          <Search className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2" />
          <Input placeholder="Search ideas or people" aria-label="Search ideas" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" />
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:flex">
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger className="w-full lg:w-44" aria-label="Status"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              {meta?.statuses.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={kind} onValueChange={setKind}>
            <SelectTrigger className="w-full lg:w-48" aria-label="Idea type"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All types</SelectItem>
              <SelectItem value="growth">Business growth</SelectItem>
              {meta?.idea_types?.map((t) => <SelectItem key={t.key} value={t.key}>{t.label}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={dept} onValueChange={setDept}>
            <SelectTrigger className="w-full lg:w-44" aria-label="Department"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All departments</SelectItem>
              {meta?.departments.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={sort} onValueChange={setSort}>
            <SelectTrigger className="w-full lg:w-44" aria-label="Sort"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="new">Newest first</SelectItem>
              <SelectItem value="score">Highest AI score</SelectItem>
              <SelectItem value="updated">Recently updated</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="flex items-center gap-2 lg:ml-auto">
          <span className="text-muted-foreground text-sm tabular-nums">{shown.length} {shown.length === 1 ? "idea" : "ideas"}</span>
          {filtered && <Button variant="ghost" size="sm" onClick={clear}><X /> Clear filters</Button>}
        </div>
      </div>
      {view === "cards" && shown.length > 0 ? (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{pg.pageItems.map((i) => <li key={i.id}><IdeaCard i={i} /></li>)}</ul>
      ) : (
        <Card className="py-0"><IdeaTable ideas={pg.pageItems} showSubmitter empty={filtered ? "No ideas match these filters." : "No ideas shared yet."} /></Card>
      )}
      <Pagination page={pg.page} pages={pg.pages} total={pg.total} onPage={pg.setPage} />
    </div>
  )
}
