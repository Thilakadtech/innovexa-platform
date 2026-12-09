"use client"

import Link from "next/link"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useEffect, useState } from "react"
import {
  BarChart3, Building2, Building, ClipboardList, Copy, History, House, Inbox, LogOut, Menu, Plus, Rocket, Scale,
  Search, Sparkles, Users,
} from "lucide-react"

import { BrandMark } from "@/components/brand"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet"
import { apiFetch, hasRole, homeFor, signOut, type SessionUser } from "@/lib/api"
import { ROLE_LABELS } from "@/lib/format"
import { cn } from "@/lib/utils"
import { useSession } from "./use-session"

type Item = { href: string; label: string; icon: React.ElementType; show: (u: SessionUser) => boolean }
type Group = { label?: string; items: Item[] }

const isPlatformOnly = (u: SessionUser) => hasRole(u, "PLT") && !hasRole(u, "EMP", "ADM")

const tenantUser = (u: SessionUser) => !isPlatformOnly(u)
const GROUPS: Group[] = [
  {
    items: [
      { href: "/home", label: "Home", icon: House, show: tenantUser },
      { href: "/employee", label: "My ideas", icon: ClipboardList, show: (u) => hasRole(u, "EMP") },
      { href: "/ideas", label: "Explore ideas", icon: Search, show: tenantUser },
    ],
  },
  {
    label: "Review",
    items: [
      { href: "/manager", label: "Review queue", icon: Inbox, show: (u) => hasRole(u, "REV", "SME", "DEP", "LDR") },
      { href: "/overlap", label: "Duplicates", icon: Copy, show: (u) => hasRole(u, "REV") },
    ],
  },
  {
    label: "Delivery",
    items: [{ href: "/delivery", label: "Initiatives & impact", icon: BarChart3, show: (u) => hasRole(u, "OWN", "DEP", "LDR", "REV", "ADM") }],
  },
  {
    label: "Admin",
    items: [
      { href: "/settings?tab=setup", label: "Setup", icon: Rocket, show: (u) => hasRole(u, "ADM") },
      { href: "/settings?tab=people", label: "People & roles", icon: Users, show: (u) => hasRole(u, "ADM") },
      { href: "/settings?tab=company", label: "Company profile", icon: Building2, show: (u) => hasRole(u, "ADM") },
      { href: "/settings?tab=policy", label: "Approval policy", icon: Scale, show: (u) => hasRole(u, "ADM") },
      { href: "/settings?tab=ai", label: "AI model", icon: Sparkles, show: (u) => hasRole(u, "ADM") },
      { href: "/settings?tab=audit", label: "Audit log", icon: History, show: (u) => hasRole(u, "ADM") },
    ],
  },
  { items: [{ href: "/company", label: "About the company", icon: Building2, show: (u) => tenantUser(u) && !hasRole(u, "ADM") }] },
  { label: "Innovexa platform", items: [{ href: "/platform", label: "Companies", icon: Building, show: (u) => hasRole(u, "PLT") }] },
]

function initials(name: string) {
  return name.split(" ").map((p) => p[0]).join("").slice(0, 2).toUpperCase()
}

function isActive(href: string, pathname: string, tab: string | null) {
  const [path, query] = href.split("?")
  if (query) return pathname === path && (tab ?? "setup") === new URLSearchParams(query).get("tab")
  return pathname === path || pathname.startsWith(path + "/")
}

function Nav({ user, pathname, onNavigate }: { user: SessionUser; pathname: string; onNavigate?: () => void }) {
  const tab = useSearchParams().get("tab")
  return (
    <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3" aria-label="Main">
      {hasRole(user, "EMP") && (
        <Button asChild className="w-full justify-start" onClick={onNavigate}>
          <Link href="/submit"><Plus /> Submit an idea</Link>
        </Button>
      )}
      {GROUPS.map((g, gi) => {
        const items = g.items.filter((i) => i.show(user))
        if (!items.length) return null
        return (
          <div key={gi} className="space-y-1">
            {g.label && <div className="text-muted-foreground px-3 pb-1 text-[11px] font-semibold tracking-wider uppercase">{g.label}</div>}
            {items.map(({ href, label, icon: Icon }) => {
              const active = isActive(href, pathname, tab)
              return (
                <Link
                  key={href}
                  href={href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative flex min-h-10 items-center gap-3 rounded-lg px-3 text-sm transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
                    active ? "bg-sidebar-accent text-navy font-semibold" : "text-sidebar-foreground/80 hover:bg-muted hover:text-navy"
                  )}
                >
                  {active && <span className="bg-brand absolute inset-y-2 left-0 w-1 rounded-full" aria-hidden />}
                  <Icon className={cn("size-[18px]", active ? "text-brand" : "text-muted-foreground")} />
                  {label}
                </Link>
              )
            })}
          </div>
        )
      })}
    </nav>
  )
}

function UserFooter({ user, onSignOut }: { user: SessionUser; onSignOut: () => void }) {
  const roles = user.roles.filter((r) => r !== "EMP" || user.roles.length === 1).map((r) => ROLE_LABELS[r] ?? r).join(", ")
  return (
    <div className="border-sidebar-border flex items-center gap-3 border-t p-4">
      <div className="bg-navy grid size-9 shrink-0 place-items-center rounded-full text-xs font-semibold text-white">{initials(user.name)}</div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium">{user.name}</div>
        <div className="text-muted-foreground truncate text-xs">{roles}</div>
      </div>
      <Button variant="ghost" size="icon" aria-label={user.password_login ? "Sign out" : "Switch user"} title={user.password_login ? "Sign out" : "Switch user"} onClick={onSignOut}>
        <LogOut />
      </Button>
    </div>
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, ready } = useSession()
  const pathname = usePathname()
  const router = useRouter()
  const isPublic = pathname === "/" || pathname === "/accept"
  const [demoMode, setDemoMode] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    apiFetch<{ demo_mode?: boolean }>("/api/health").then((h) => setDemoMode(!!h.demo_mode)).catch(() => {})
  }, [])

  useEffect(() => {
    if (ready && !user && !isPublic) router.replace("/")
  }, [ready, user, isPublic, router])

  if (isPublic) return <>{children}</>
  if (!ready || !user) return null

  const out = async () => {
    await signOut()
    router.replace("/")
  }
  const sub = user.tenant_name ?? null

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="focus:bg-background sr-only z-50 rounded-md p-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
      <aside className="bg-sidebar border-sidebar-border sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r lg:flex">
        <Link href={homeFor(user)} className="px-5 py-5"><BrandMark sub={sub} /></Link>
        <Nav user={user} pathname={pathname} />
        <UserFooter user={user} onSignOut={out} />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Phone and tablet top bar */}
        <header className="bg-sidebar/95 border-sidebar-border sticky top-0 z-40 flex h-14 items-center gap-2 border-b px-3 backdrop-blur lg:hidden">
          <Button variant="ghost" size="icon" aria-label="Open menu" onClick={() => setMenuOpen(true)}><Menu className="size-5" /></Button>
          <Link href={homeFor(user)} className="min-w-0"><BrandMark sub={sub} /></Link>
          {hasRole(user, "EMP") && (
            <Button asChild size="sm" className="ml-auto"><Link href="/submit"><Plus /> <span className="hidden sm:inline">Submit idea</span><span className="sm:hidden">New</span></Link></Button>
          )}
        </header>
        <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
          <SheetContent>
            <SheetTitle className="sr-only">Menu</SheetTitle>
            <SheetDescription className="sr-only">Main navigation</SheetDescription>
            <div className="py-5 pr-14 pl-5"><BrandMark sub={sub} /></div>
            <Nav user={user} pathname={pathname} onNavigate={() => setMenuOpen(false)} />
            <UserFooter user={user} onSignOut={out} />
          </SheetContent>
        </Sheet>

        <main id="main" className="min-w-0 flex-1">
          {demoMode && !user.password_login && (
            <div role="status" className="border-b border-amber-200 bg-[#FFF4DA] px-4 py-1.5 text-xs text-[#7A4A06] sm:px-8">
              Demo identity. Fictional data only.
            </div>
          )}
          <div className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-8 lg:px-10">{children}</div>
        </main>
      </div>
    </div>
  )
}
