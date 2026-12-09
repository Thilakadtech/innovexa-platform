"use client"

import { useMemo, useState } from "react"
import { ChevronLeft, ChevronRight } from "lucide-react"

import { cn } from "@/lib/utils"

export const PAGE_SIZE = 10

/** Client-side paging for a list. Goes back to page 1 when the list length or resetKey (e.g. a filter) changes. */
export function usePaged<T>(items: T[], resetKey = "", size = PAGE_SIZE) {
  const key = `${items.length}|${resetKey}`
  const [state, setState] = useState({ page: 1, key })
  const pages = Math.max(1, Math.ceil(items.length / size))
  const page = state.key === key ? state.page : 1
  const setPage = (p: number) => setState({ page: p, key })
  const current = Math.min(Math.max(1, page), pages)
  const pageItems = useMemo(() => items.slice((current - 1) * size, current * size), [items, current, size])
  return { page: current, pages, setPage, pageItems, total: items.length, size }
}

/** Page numbers with ellipses, e.g. 1 … 4 5 6 … 12 */
function pageList(page: number, pages: number): (number | "gap")[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1)
  const out: (number | "gap")[] = [1]
  const start = Math.max(2, Math.min(page - 1, pages - 4))
  const end = Math.min(pages - 1, Math.max(page + 1, 5))
  if (start > 2) out.push("gap")
  for (let p = start; p <= end; p++) out.push(p)
  if (end < pages - 1) out.push("gap")
  out.push(pages)
  return out
}

/** Jira-style pager: "1–10 of 42" and ‹ 1 2 3 … › . Renders nothing for 10 records or fewer. */
export function Pagination({ page, pages, total, size = PAGE_SIZE, onPage, className }: {
  page: number; pages: number; total: number; size?: number; onPage: (p: number) => void; className?: string
}) {
  if (total <= size) return null
  const from = (page - 1) * size + 1
  const to = Math.min(total, page * size)
  const btn = "inline-flex h-8 min-w-8 items-center justify-center rounded-md px-2 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
  return (
    <nav aria-label="Pagination" className={cn("flex flex-col items-center justify-between gap-2 pt-3 sm:flex-row", className)}>
      <p className="text-muted-foreground text-sm tabular-nums">{from}–{to} of {total}</p>
      <div className="flex items-center gap-1">
        <button type="button" className={cn(btn, "hover:bg-muted disabled:pointer-events-none disabled:opacity-40")}
          onClick={() => onPage(page - 1)} disabled={page <= 1} aria-label="Previous page"><ChevronLeft className="size-4" /></button>
        {pageList(page, pages).map((p, i) => p === "gap"
          ? <span key={`gap-${i}`} className="text-muted-foreground px-1 text-sm" aria-hidden>…</span>
          : <button key={p} type="button" onClick={() => onPage(p)} aria-current={p === page ? "page" : undefined}
              className={cn(btn, p === page ? "bg-navy text-white" : "hover:bg-muted text-foreground")}>{p}</button>)}
        <button type="button" className={cn(btn, "hover:bg-muted disabled:pointer-events-none disabled:opacity-40")}
          onClick={() => onPage(page + 1)} disabled={page >= pages} aria-label="Next page"><ChevronRight className="size-4" /></button>
      </div>
    </nav>
  )
}

/** Pages any list where a hook can't be placed (e.g. after an early return): children render one page. */
export function Paged<T>({ items, resetKey = "", children }: {
  items: T[]; resetKey?: string; children: (pageItems: T[]) => React.ReactNode
}) {
  const pg = usePaged(items, resetKey)
  return <>{children(pg.pageItems)}<Pagination page={pg.page} pages={pg.pages} total={pg.total} onPage={pg.setPage} /></>
}
