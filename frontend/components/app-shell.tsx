"use client"

import Link from "next/link"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useEffect, useState } from "react"
import { Building2, Lightbulb, Lock, LogOut, Menu, Plus, Search, ShieldCheck } from "lucide-react"

import { BrandMark } from "@/components/brand"
import { NotificationsBell } from "@/components/notifications"
import { CommandPalette } from "@/components/command-palette"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet"
import { can, isPlatformOnly, routeAccess } from "@/lib/access"
import { apiFetch, homeFor, setSession, signOut, type SessionUser } from "@/lib/api"
import { ROLE_LABELS } from "@/lib/format"
import { navFor } from "@/lib/nav"
import type { IdeaSummary } from "@/lib/types"
import { cn } from "@/lib/utils"
import { useSession } from "./use-session"

function initials(name: string) {
  return name.split(" ").map((p) => p[0]).join("").slice(0, 2).toUpperCase()
}

function isActive(href: string, pathname: string, tab: string | null) {
  const [path, query] = href.split("?")
  if (query) return pathname === path && (tab ?? "company") === new URLSearchParams(query).get("tab")
  return pathname === path || (path !== "/platform" && pathname.startsWith(path + "/"))
}

/** Navy navigation rail: calm, always in the same place, one orange action. */
function Nav({ user, pathname, inbox, onNavigate }: { user: SessionUser; pathname: string; inbox: number; onNavigate?: () => void }) {
  const tab = useSearchParams().get("tab")
  return (
    <nav className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 pb-4" aria-label="Main">
      {can.problems(user) && (
        <div className="space-y-1.5">
          <Button asChild size="lg" className="w-full justify-start rounded-xl" onClick={onNavigate}>
            <Link href="/problems/new"><Plus /> File a problem</Link>
          </Button>
          {can.submit(user) && (
            <Button asChild variant="ghost" className="w-full justify-start rounded-xl text-white/80 hover:bg-white/10 hover:text-white" onClick={onNavigate}>
              <Link href="/submit"><Lightbulb /> Share an idea</Link>
            </Button>
          )}
        </div>
      )}
      {navFor(user).map((g, gi) => (
        <div key={gi} className="space-y-0.5">
          {g.label && <div className="px-3 pb-1.5 text-[11px] font-semibold tracking-wider text-white/60 uppercase">{g.label}</div>}
          {g.items.map(({ href, label, icon: Icon }) => {
            const active = isActive(href, pathname, tab)
            const count = href === "/manager" || (href === "/home" && !can.review(user)) ? inbox : 0
            return (
              <Link key={href} href={href} onClick={onNavigate} aria-current={active ? "page" : undefined}
                className={cn(
                  "group relative flex min-h-10 items-center gap-3 rounded-xl px-3 text-sm transition-colors focus-visible:ring-2 focus-visible:ring-[#FFB08A] focus-visible:outline-none",
                  active ? "bg-white/[0.09] font-semibold text-white" : "text-white/75 hover:bg-white/[0.06] hover:text-white"
                )}>
                {active && <span className="bg-brand absolute inset-y-2 left-0 w-[3px] rounded-full" aria-hidden />}
                <Icon className={cn("size-[18px] shrink-0", active ? "text-brand" : "text-white/60 group-hover:text-white/90")} aria-hidden />
                <span className="flex-1 truncate">{label}</span>
                {count > 0 && <span className="bg-brand text-navy rounded-full px-1.5 text-[11px] leading-5 font-semibold tabular-nums" aria-label={`${count} waiting`}>{count}</span>}
              </Link>
            )
          })}
        </div>
      ))}
    </nav>
  )
}

function Workspace({ user, demo }: { user: SessionUser; demo: boolean }) {
  const platform = isPlatformOnly(user)
  return (
    <div className="mx-3 mb-5 flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.05] p-3" aria-label="Current workspace">
      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/10 text-white">
        {platform ? <ShieldCheck className="size-[18px]" aria-hidden /> : <Building2 className="size-[18px]" aria-hidden />}
      </span>
      <div className="min-w-0 flex-1">
        <div className="text-[11px] font-medium tracking-wider text-white/60 uppercase">{platform ? "Platform console" : "Workspace"}</div>
        <div className="truncate text-sm leading-snug font-semibold text-white" title={user.tenant_name ?? ""}>{user.tenant_name ?? "Your company"}</div>
      </div>
      {demo && !platform && <span className="rounded-md bg-[#FFB02E] px-1.5 py-0.5 text-[10px] font-bold text-[#0B1F3B]">DEMO</span>}
    </div>
  )
}

function NoAccess({ reason, home }: { reason: string; home: string }) {
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <span className="bg-muted mx-auto mb-4 grid size-12 place-items-center rounded-full"><Lock className="text-muted-foreground size-5" aria-hidden /></span>
      <h1 className="text-xl font-semibold">This page isn&apos;t part of your role</h1>
      <p className="text-muted-foreground mt-2 text-sm">{reason} Ask your company administrator if you need access.</p>
      <Button asChild className="mt-6"><Link href={home}>Go to my home</Link></Button>
    </div>
  )
}

function UserFooter({ user, onSignOut }: { user: SessionUser; onSignOut: () => void }) {
  const roles = user.roles.map((r) => ROLE_LABELS[r] ?? r).join(", ")
  return (
    <div className="flex items-center gap-3 border-t border-white/10 p-4">
      <div className="bg-brand text-navy grid size-9 shrink-0 place-items-center rounded-full text-xs font-bold">{initials(user.name)}</div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium text-white">{user.name}</div>
        <div className="truncate text-xs text-white/60">{roles}</div>
      </div>
      <Button variant="ghost" size="icon" className="text-white/70 hover:bg-white/10 hover:text-white"
        aria-label={user.password_login ? "Sign out" : "Switch user"} title={user.password_login ? "Sign out" : "Switch user"} onClick={onSignOut}>
        <LogOut />
      </Button>
    </div>
  )
}

function SearchButton({ onOpen, className }: { onOpen: () => void; className?: string }) {
  return (
    <button type="button" onClick={onOpen} aria-label="Search pages and ideas (Ctrl K)"
      className={cn("bg-card hover:border-input text-muted-foreground focus-visible:ring-ring flex h-10 items-center gap-2.5 rounded-xl border px-3 text-sm shadow-xs transition-colors focus-visible:ring-2 focus-visible:outline-none", className)}>
      <Search className="size-4" aria-hidden />
      <span className="flex-1 text-left">Search or jump to…</span>
      <kbd className="bg-muted rounded-md border px-1.5 py-0.5 text-[11px] font-medium">Ctrl K</kbd>
    </button>
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, ready } = useSession()
  const pathname = usePathname()
  const router = useRouter()
  const isPublic = pathname === "/" || pathname === "/accept"
  const [demoMode, setDemoMode] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [inboxItems, setInboxItems] = useState<IdeaSummary[]>([])
  const inbox = inboxItems.length

  useEffect(() => {
    apiFetch<{ demo_mode?: boolean }>("/api/health").then((h) => setDemoMode(!!h.demo_mode)).catch(() => {})
  }, [])

  useEffect(() => {
    if (ready && !user && !isPublic) router.replace("/")
  }, [ready, user, isPublic, router])

  // Keep the workspace status fresh (e.g. setup finished in another tab), so menus and home follow it.
  useEffect(() => {
    if (!user || isPublic) return
    apiFetch<{ tenant_status?: string | null; is_manager?: boolean; is_panel?: boolean; programmes_open?: { key: string; name: string }[]; programmes_enabled?: boolean }>("/api/me").then((m) => {
      const open = JSON.stringify(m.programmes_open ?? [])
      if ((m.tenant_status ?? null) !== (user.tenant_status ?? null) || !!m.is_manager !== !!user.is_manager
          || !!m.is_panel !== !!user.is_panel || open !== JSON.stringify(user.programmes_open ?? [])
          || !!m.programmes_enabled !== !!user.programmes_enabled)
        setSession({ ...user, tenant_status: m.tenant_status ?? null, is_manager: !!m.is_manager, is_panel: !!m.is_panel,
          programmes_open: m.programmes_open ?? [], programmes_enabled: !!m.programmes_enabled })
    }).catch(() => {})
  }, [user, isPublic])

  // How many ideas wait on this person (triage, review, decision or their own revision).
  useEffect(() => {
    if (!user || isPublic || !can.explore(user)) return
    const load = () => apiFetch<IdeaSummary[]>("/api/ideas?action=true").then(setInboxItems).catch(() => {})
    load()
    const t = setInterval(load, 30000)
    return () => clearInterval(t)
  }, [user, isPublic, pathname])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPaletteOpen((o) => !o) }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [])

  if (isPublic) return <>{children}</>
  if (!ready || !user) return null

  const out = async () => {
    await signOut()
    router.replace("/")
  }
  const access = routeAccess(pathname, user)
  const isDemo = demoMode && !user.password_login
  const inboxHref = can.review(user) ? "/manager" : "/employee?group=revise"

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="focus:bg-background sr-only z-50 rounded-md p-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
      <aside className="bg-sidebar dot-grid sticky top-0 hidden h-screen w-[264px] shrink-0 flex-col lg:flex">
        <Link href={homeFor(user)} className="px-5 pt-6 pb-5"><BrandMark dark /></Link>
        <Workspace user={user} demo={isDemo} />
        <Nav user={user} pathname={pathname} inbox={inbox} />
        <UserFooter user={user} onSignOut={out} />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Desktop top bar: search first, then what is waiting on you. */}
        <header className="bg-background/80 sticky top-0 z-30 hidden h-16 items-center gap-3 border-b border-transparent px-10 backdrop-blur-md lg:flex">
          <SearchButton onOpen={() => setPaletteOpen(true)} className="w-full max-w-md" />
          <div className="ml-auto flex items-center gap-2">
            {isDemo && <span role="status" className="rounded-full bg-[#FFF4DA] px-3 py-1 text-xs font-medium text-[#7A4A06]">Demo identity · fictional data</span>}
            {can.explore(user) && (
              <NotificationsBell items={inboxItems} allHref={inboxHref} />
            )}
          </div>
        </header>

        {/* Phone and tablet top bar */}
        <header className="bg-sidebar sticky top-0 z-40 flex h-14 items-center gap-1.5 px-2 lg:hidden">
          <Button variant="ghost" size="icon" className="text-white hover:bg-white/10 hover:text-white" aria-label="Open menu" onClick={() => setMenuOpen(true)}><Menu className="size-5" /></Button>
          <Link href={homeFor(user)} className="min-w-0 shrink-0"><BrandMark dark /></Link>
          <div className="ml-auto flex items-center gap-1">
            <Button variant="ghost" size="icon" className="text-white hover:bg-white/10 hover:text-white" aria-label="Search" onClick={() => setPaletteOpen(true)}><Search className="size-5" /></Button>
            {can.explore(user) && (
              <NotificationsBell items={inboxItems} allHref={inboxHref} dark />
            )}
            {can.submit(user) && pathname !== "/submit" && (
              <Button asChild size="sm" className="ml-1"><Link href="/submit"><Plus /> New</Link></Button>
            )}
          </div>
        </header>
        <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
          <SheetContent className="bg-sidebar dot-grid border-0 text-white">
            <SheetTitle className="sr-only">Menu</SheetTitle>
            <SheetDescription className="sr-only">Main navigation</SheetDescription>
            <div className="py-5 pr-14 pl-5"><BrandMark dark /></div>
            <Workspace user={user} demo={isDemo} />
            <Nav user={user} pathname={pathname} inbox={inbox} onNavigate={() => setMenuOpen(false)} />
            <UserFooter user={user} onSignOut={out} />
          </SheetContent>
        </Sheet>
        <CommandPalette user={user} open={paletteOpen} onOpenChange={setPaletteOpen} />

        <main id="main" className="min-w-0 flex-1">
          {isDemo && <div role="status" className="bg-[#FFF4DA] px-4 py-1.5 text-xs text-[#7A4A06] lg:hidden">Demo identity. Fictional data only.</div>}
          <div className="w-full px-4 py-6 sm:px-6 sm:py-8 lg:px-10 lg:pt-4">
            {access.ok ? children : <NoAccess reason={access.reason} home={homeFor(user)} />}
          </div>
        </main>
      </div>
    </div>
  )
}
