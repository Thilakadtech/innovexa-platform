"use client"

import Link from "next/link"
import { useState } from "react"
import { Popover } from "radix-ui"
import { Bell, CheckCircle2, ChevronRight } from "lucide-react"

import { Button } from "@/components/ui/button"
import type { IdeaSummary } from "@/lib/types"
import { cn } from "@/lib/utils"

const WHAT: Record<string, string> = {
  triage: "Triage this new idea",
  review: "Your review is requested",
  decide: "Ready for your decision",
  revise: "Changes requested on your idea",
}
const SEEN_KEY = "innovexa:notifications:seen"

function ago(iso: string) {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (m < 1) return "just now"
  if (m < 60) return `${m} min ago`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} h ago`
  const d = Math.round(h / 24)
  return d < 30 ? `${d} d ago` : new Date(iso).toLocaleDateString()
}

function seenIds(): string[] {
  try { return JSON.parse(localStorage.getItem(SEEN_KEY) || "[]") } catch { return [] }
}

/** Bell with a panel of what needs this person now (triage, review, decision, or a revision of their own idea).
 *  Items stay until acted on; the dot marks ones that arrived since the panel was last opened on this device. */
export function NotificationsBell({ items, allHref, dark }: { items: IdeaSummary[]; allHref: string; dark?: boolean }) {
  const [open, setOpen] = useState(false)
  const [seen, setSeen] = useState<string[]>(() => (typeof window === "undefined" ? [] : seenIds()))
  const key = (i: IdeaSummary) => `${i.id}:${i.my_action}:${i.revision}`
  const unseen = items.filter((i) => !seen.includes(key(i))).length
  const onOpenChange = (o: boolean) => {
    setOpen(o)
    if (!o) {  // mark as seen when the panel closes, so the dots are visible while it is open
      const ids = items.map(key)
      localStorage.setItem(SEEN_KEY, JSON.stringify(ids))
      setSeen(ids)
    }
  }
  return (
    <Popover.Root open={open} onOpenChange={onOpenChange}>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon" className={cn("relative", dark && "text-white hover:bg-white/10 hover:text-white")}
          aria-label={items.length ? `Notifications: ${items.length} need you` : "Notifications"}>
          <Bell className="size-5" />
          {items.length > 0 && (
            <span className={cn("absolute -top-0.5 -right-0.5 min-w-5 rounded-full px-1 text-[11px] leading-5 font-bold tabular-nums",
              unseen ? "bg-brand text-navy" : (dark ? "bg-white text-navy" : "bg-navy text-white"))}>{items.length}</span>
          )}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} collisionPadding={8}
          className="bg-card z-50 w-[min(380px,calc(100vw-16px))] overflow-hidden rounded-2xl border shadow-lg outline-none">
          <div className="flex items-center justify-between border-b px-4 py-3">
            <span className="font-semibold">Notifications</span>
            <span className="text-muted-foreground text-xs">{items.length ? `${items.length} need you` : "All caught up"}</span>
          </div>
          {items.length ? (
            <ul className="max-h-[60vh] divide-y overflow-y-auto">
              {items.slice(0, 20).map((i) => (
                <li key={i.id}>
                  <Popover.Close asChild>
                    <Link href={`/ideas/${i.id}`} className="hover:bg-muted/60 flex items-start gap-3 px-4 py-3">
                      <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", seen.includes(key(i)) ? "bg-transparent" : "bg-brand")} aria-hidden />
                      <span className="min-w-0 flex-1">
                        <span className="text-navy block text-sm font-medium">{WHAT[i.my_action ?? ""] ?? "Needs your attention"}</span>
                        <span className="block truncate text-sm">{i.title}</span>
                        <span className="text-muted-foreground block text-xs">{i.id} · {i.status} · {ago(i.updated_at)}</span>
                      </span>
                      <ChevronRight className="text-muted-foreground mt-1 size-4 shrink-0" aria-hidden />
                    </Link>
                  </Popover.Close>
                </li>
              ))}
            </ul>
          ) : (
            <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
              <CheckCircle2 className="text-muted-foreground size-8" aria-hidden />
              <p className="text-muted-foreground text-sm">Nothing needs you right now.</p>
            </div>
          )}
          <Popover.Close asChild>
            <Link href={allHref} className="hover:bg-muted/60 block border-t px-4 py-2.5 text-center text-sm font-medium">Open all</Link>
          </Popover.Close>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
