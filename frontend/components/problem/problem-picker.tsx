"use client"

import Link from "next/link"
import { useEffect, useMemo, useState } from "react"
import { Check, Plus, Search, Target, X } from "lucide-react"

import { ValidationBadge } from "@/components/problem/badges"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { apiFetch } from "@/lib/api"
import type { ProblemList, ProblemSummary } from "@/lib/problems"
import { cn } from "@/lib/utils"

/** Pick the problem statement(s) an idea solves. Every idea starts from a filed problem. */
export function ProblemPicker({ value, onChange, newHref = "/problems/new?then=submit" }: {
  value: string[]; onChange: (ids: string[]) => void; newHref?: string
}) {
  const [all, setAll] = useState<ProblemSummary[] | null>(null)
  const [q, setQ] = useState("")
  useEffect(() => {
    apiFetch<ProblemList>("/api/problems").then((r) => setAll(r.problems.filter((p) => p.status !== "closed"))).catch(() => setAll([]))
  }, [])
  const chosen = useMemo(() => (all ?? []).filter((p) => value.includes(p.id)), [all, value])
  const shown = useMemo(() => {
    const n = q.trim().toLowerCase()
    return (all ?? []).filter((p) => !value.includes(p.id) && (!n || `${p.id} ${p.title} ${p.statement} ${p.department}`.toLowerCase().includes(n))).slice(0, 6)
  }, [all, q, value])
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id])

  return (
    <div className="space-y-3">
      {chosen.length > 0 && (
        <ul className="space-y-2" aria-label="Problems this idea solves">
          {chosen.map((p) => (
            <li key={p.id} className="border-navy bg-card ring-navy flex items-start gap-3 rounded-xl border p-3 ring-1">
              <span className="bg-navy grid size-8 shrink-0 place-items-center rounded-lg text-white"><Target className="size-4" aria-hidden /></span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium">{p.title}</span>
                  <span className="text-muted-foreground text-xs">{p.id} · {p.department}</span><ValidationBadge status={p.validation_status} /></div>
                <p className="text-muted-foreground mt-0.5 line-clamp-2 text-xs">{p.statement}</p>
              </div>
              <Button type="button" variant="ghost" size="icon" aria-label={`Remove ${p.title}`} onClick={() => toggle(p.id)}><X /></Button>
            </li>
          ))}
        </ul>
      )}
      <div className="relative">
        <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2" aria-hidden />
        <Input className="pl-9" value={q} onChange={(e) => setQ(e.target.value)}
          placeholder={chosen.length ? "Add another problem this idea also solves…" : "Search problem statements…"} aria-label="Search problem statements" />
      </div>
      {all === null ? <p className="text-muted-foreground text-sm">Loading problems…</p> : (
        <ul className="space-y-1.5">
          {shown.map((p) => (
            <li key={p.id}>
              <button type="button" onClick={() => toggle(p.id)}
                className={cn("bg-card hover:bg-muted/40 flex w-full items-start gap-3 rounded-xl border p-3 text-left text-sm transition-colors")}>
                <span className="border-input grid size-5 shrink-0 place-items-center rounded-full border">{value.includes(p.id) && <Check className="size-3" />}</span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2"><span className="font-medium">{p.title}</span>
                    <span className="text-muted-foreground text-xs">{p.id} · {p.department} · {p.idea_count} idea{p.idea_count === 1 ? "" : "s"}</span></span>
                  <span className="text-muted-foreground line-clamp-1 block text-xs">{p.statement}</span>
                </span>
                <ValidationBadge status={p.validation_status} className="shrink-0" />
              </button>
            </li>
          ))}
          {shown.length === 0 && (
            <li className="text-muted-foreground rounded-xl border border-dashed p-3 text-sm">
              {all.length === 0 ? "No problem statements yet." : q ? "No problem matches your search." : "You have picked every open problem."}
            </li>
          )}
        </ul>
      )}
      <Button asChild variant="outline" size="sm"><Link href={newHref}><Plus /> File a new problem statement</Link></Button>
    </div>
  )
}
