"use client"

import { useRouter } from "next/navigation"
import { useEffect, useMemo, useRef, useState } from "react"
import { ArrowRight, CornerDownLeft, Lightbulb, Plus, Search } from "lucide-react"

import { StatusBadge } from "@/components/status-badge"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { can } from "@/lib/access"
import { apiFetch, type SessionUser } from "@/lib/api"
import { navFor } from "@/lib/nav"
import type { IdeaSummary } from "@/lib/types"
import { cn } from "@/lib/utils"

type Row = { key: string; label: string; sub?: string; icon: React.ElementType; href: string; idea?: IdeaSummary; group: string }

/** Ctrl+K / Cmd+K: jump to any page or idea, or start a new idea, without hunting through menus. */
export function CommandPalette({ user, open, onOpenChange }: { user: SessionUser; open: boolean; onOpenChange: (o: boolean) => void }) {
  const router = useRouter()
  const [q, setQ] = useState("")
  const [ideas, setIdeas] = useState<IdeaSummary[]>([])
  const [active, setActive] = useState(0)
  const list = useRef<HTMLUListElement>(null)
  const ideaAccess = can.explore(user)

  useEffect(() => {
    if (!open || !ideaAccess || q.trim().length < 2) return
    const t = setTimeout(() => {
      apiFetch<IdeaSummary[]>(`/api/ideas?q=${encodeURIComponent(q.trim())}`).then((r) => setIdeas(r.slice(0, 6))).catch(() => setIdeas([]))
    }, 180)
    return () => clearTimeout(t)
  }, [q, open, ideaAccess])

  const rows = useMemo<Row[]>(() => {
    const ql = q.trim().toLowerCase()
    const out: Row[] = []
    if (can.submit(user) && (!ql || "submit new idea share".includes(ql) || ql.startsWith("new")))
      out.push({ key: "submit", label: "Submit a new idea", sub: "Share it in your own words", icon: Plus, href: "/submit", group: "Actions" })
    for (const g of navFor(user)) for (const i of g.items) {
      if (!ql || i.label.toLowerCase().includes(ql) || (i.hint ?? "").toLowerCase().includes(ql))
        out.push({ key: i.href, label: i.label, sub: i.hint ?? g.label, icon: i.icon, href: i.href, group: "Go to" })
    }
    if (ql.length >= 2) for (const i of ideas)
      out.push({ key: i.id, label: i.title, sub: `${i.id} · ${i.department}`, icon: Lightbulb, href: `/ideas/${i.id}`, idea: i, group: "Ideas" })
    return out
  }, [q, ideas, user])

  const go = (r: Row) => { onOpenChange(false); setQ(""); router.push(r.href) }
  const pick = Math.min(active, Math.max(rows.length - 1, 0))

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((pick + 1) % Math.max(rows.length, 1)) }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive((pick - 1 + rows.length) % Math.max(rows.length, 1)) }
    if (e.key === "Enter" && rows[pick]) { e.preventDefault(); go(rows[pick]) }
  }
  useEffect(() => { list.current?.querySelector(`[data-i="${pick}"]`)?.scrollIntoView({ block: "nearest" }) }, [pick])

  let last = ""
  return (
    <Dialog open={open} onOpenChange={(o) => { onOpenChange(o); if (!o) setQ("") }}>
      <DialogContent showCloseButton={false} className="top-[12vh] translate-y-0 gap-0 overflow-hidden rounded-2xl p-0 sm:max-w-xl">
        <DialogTitle className="sr-only">Search Innovexa</DialogTitle>
        <DialogDescription className="sr-only">Type to find a page or an idea. Use the arrow keys and Enter.</DialogDescription>
        <div className="flex items-center gap-3 border-b px-4">
          <Search className="text-muted-foreground size-5 shrink-0" aria-hidden />
          <input autoFocus value={q} onChange={(e) => { setQ(e.target.value); setActive(0) }} onKeyDown={onKey}
            placeholder={ideaAccess ? "Search pages and ideas…" : "Search pages…"} aria-label="Search pages and ideas"
            role="combobox" aria-expanded aria-controls="cmdk-list" aria-activedescendant={rows[pick] ? `cmdk-${pick}` : undefined}
            className="placeholder:text-muted-foreground h-14 flex-1 bg-transparent text-base outline-none" />
          <kbd className="text-muted-foreground hidden rounded-md border px-1.5 py-0.5 text-[11px] sm:inline">Esc</kbd>
        </div>
        <ul ref={list} id="cmdk-list" role="listbox" className="max-h-[60vh] overflow-y-auto p-2">
          {!rows.length && <li className="text-muted-foreground px-3 py-10 text-center text-sm">No match. Try another word.</li>}
          {rows.map((r, n) => {
            const head = r.group !== last ? r.group : null
            last = r.group
            return (
              <li key={r.key} role="presentation">
                {head && <div className="text-muted-foreground px-3 pt-3 pb-1 text-[11px] font-semibold tracking-wider uppercase">{head}</div>}
                <div id={`cmdk-${n}`} data-i={n} role="option" aria-selected={n === pick} onMouseMove={() => setActive(n)} onClick={() => go(r)}
                  className={cn("flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5", n === pick ? "bg-accent" : "")}>
                  <span className={cn("grid size-9 shrink-0 place-items-center rounded-lg", r.group === "Actions" ? "bg-brand text-navy" : "bg-muted text-navy")}><r.icon className="size-[18px]" /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{r.label}</span>
                    {r.sub && <span className="text-muted-foreground block truncate text-xs">{r.sub}</span>}
                  </span>
                  {r.idea ? <StatusBadge status={r.idea.status} className="hidden sm:inline-flex" /> : n === pick ? <CornerDownLeft className="text-muted-foreground size-4" /> : <ArrowRight className="text-muted-foreground/0 size-4" />}
                </div>
              </li>
            )
          })}
        </ul>
        <div className="text-muted-foreground hidden items-center gap-4 border-t px-4 py-2 text-[11px] sm:flex">
          <span><kbd className="rounded border px-1">↑</kbd> <kbd className="rounded border px-1">↓</kbd> move</span>
          <span><kbd className="rounded border px-1">Enter</kbd> open</span>
          <span className="ml-auto">Tip: press Ctrl K anywhere</span>
        </div>
      </DialogContent>
    </Dialog>
  )
}
