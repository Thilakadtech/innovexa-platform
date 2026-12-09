"use client"

import { Suspense, useEffect, useMemo, useState } from "react"
import { useSearchParams } from "next/navigation"

import { IdeaTable } from "@/components/idea-table"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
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
  const shown = useMemo(() => ideas, [ideas])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Explore ideas</h1>
        <p className="text-muted-foreground text-sm">
          Every submitted idea is discoverable company-wide, so you can build on others&apos; work. Sensitive ideas are
          visible only to their contributor and authorised reviewers.
        </p>
      </div>
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>Ideas</CardTitle>
            <CardDescription>{shown.length} found</CardDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            <Input placeholder="Search title, description, contributor…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
            <Select value={status} onValueChange={setStatus}>
              <SelectTrigger className="w-44"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All statuses</SelectItem>
                {meta?.statuses.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={kind} onValueChange={setKind}>
              <SelectTrigger className="w-48"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All idea types</SelectItem>
                <SelectItem value="growth">All business-growth ideas</SelectItem>
                {meta?.idea_types?.map((t) => <SelectItem key={t.key} value={t.key}>{t.label}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={dept} onValueChange={setDept}>
              <SelectTrigger className="w-40"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All departments</SelectItem>
                {meta?.departments.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        </CardHeader>
        <CardContent><IdeaTable ideas={shown} showSubmitter /></CardContent>
      </Card>
    </div>
  )
}
