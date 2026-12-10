"use client"

import Link from "next/link"
import { useEffect, useMemo, useState } from "react"
import { Lightbulb, Plus, Search, Target, Users } from "lucide-react"

import { PageHeader } from "@/components/page-header"
import { Pagination, usePaged } from "@/components/pagination"
import { SeverityBadge, ValidationBadge, ValueBadge } from "@/components/problem/badges"
import { useSession } from "@/components/use-session"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import type { ProblemList, ProblemSummary } from "@/lib/problems"

/** Problem backlog: where the pain is, before anyone has a solution. Every idea starts from one of these. */
export default function ProblemsPage() {
  const { user } = useSession()
  const [data, setData] = useState<ProblemList | null>(null)
  const [q, setQ] = useState("")
  const [show, setShow] = useState("open")
  const [sort, setSort] = useState("new")
  const [error, setError] = useState("")
  useEffect(() => { apiFetch<ProblemList>("/api/problems").then(setData).catch((e) => setError(e.message)) }, [])
  const rows = useMemo(() => {
    const n = q.trim().toLowerCase()
    let r = (data?.problems ?? []).filter((p) => !n || `${p.id} ${p.title} ${p.statement} ${p.department}`.toLowerCase().includes(n))
    if (show === "open") r = r.filter((p) => p.status === "open")
    if (show === "no_ideas") r = r.filter((p) => p.status === "open" && p.idea_count === 0)
    if (show === "validated") r = r.filter((p) => p.validation_status === "validated" || p.validation_status === "partially_validated")
    if (show === "mine") r = r.filter((p) => p.submitter_id === user?.id)
    if (sort === "support") r = [...r].sort((a, b) => b.supporters - a.supporters)
    if (sort === "ideas") r = [...r].sort((a, b) => b.idea_count - a.idea_count)
    return r
  }, [data, q, show, sort, user])
  const pg = usePaged(rows, `${q}|${show}|${sort}`)

  return (
    <div className="w-full">
      <PageHeader title="Problem statements"
        sub={`Every idea starts from a problem. File what hurts with your evidence, say "me too" on problems you have, and propose ideas that solve them.${data?.visibility === "department" ? " You see your department's problems." : ""}`}
        actions={<Button asChild><Link href="/problems/new"><Plus /> File a problem</Link></Button>} />
      {error && <Alert variant="destructive" className="mb-4"><AlertDescription>{error}</AlertDescription></Alert>}
      <div className="mb-4 flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2" aria-hidden />
          <Input className="pl-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search problems" aria-label="Search problems" />
        </div>
        <Select value={show} onValueChange={setShow}>
          <SelectTrigger className="sm:w-48" aria-label="Show"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="open">Open problems</SelectItem>
            <SelectItem value="no_ideas">Open, no ideas yet</SelectItem>
            <SelectItem value="validated">Validated</SelectItem>
            <SelectItem value="mine">Filed by me</SelectItem>
            <SelectItem value="all">All problems</SelectItem>
          </SelectContent>
        </Select>
        <Select value={sort} onValueChange={setSort}>
          <SelectTrigger className="sm:w-44" aria-label="Sort"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="new">Newest first</SelectItem>
            <SelectItem value="support">Most &ldquo;me too&rdquo;</SelectItem>
            <SelectItem value="ideas">Most ideas</SelectItem>
          </SelectContent>
        </Select>
      </div>
      {data && rows.length === 0 ? (
        <Card><CardContent className="py-12 text-center">
          <span className="bg-muted mx-auto mb-3 grid size-12 place-items-center rounded-full"><Target className="text-navy size-5" /></span>
          <p className="font-medium">{data.problems.length ? "No problem matches." : "No problem statements yet."}</p>
          <p className="text-muted-foreground mt-1 text-sm">Start with what slows you down, costs money or frustrates customers.</p>
          <Button asChild className="mt-4"><Link href="/problems/new"><Plus /> File the first problem</Link></Button>
        </CardContent></Card>
      ) : (
        <div className="grid gap-3">
          {pg.pageItems.map((p) => <Row key={p.id} p={p} />)}
        </div>
      )}
      <Pagination page={pg.page} pages={pg.pages} total={pg.total} onPage={pg.setPage} className="mt-4" />
    </div>
  )
}

function Row({ p }: { p: ProblemSummary }) {
  return (
    <Link href={`/problems/${p.id}`} className="bg-card hover:border-navy/40 block rounded-2xl border p-4 shadow-xs transition-colors sm:p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-[15px] font-semibold">{p.title}</h2>
        <ValidationBadge status={p.validation_status} />
        <SeverityBadge level={p.severity} />
        <ValueBadge level={p.value_level} />
        {p.status !== "open" && <span className="text-muted-foreground text-xs font-medium uppercase">{p.status}</span>}
      </div>
      <p className="text-muted-foreground mt-1 line-clamp-2 text-sm">{p.statement}</p>
      <div className="text-muted-foreground mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        <span>{p.id} · {p.department}</span>
        <span>Filed by {p.submitter}, {fmtDate(p.created_at)}</span>
        <span className="inline-flex items-center gap-1"><Users className="size-3" /> {p.supporters} also have it</span>
        <span className="inline-flex items-center gap-1"><Lightbulb className="size-3" /> {p.idea_count} idea{p.idea_count === 1 ? "" : "s"}</span>
      </div>
    </Link>
  )
}
