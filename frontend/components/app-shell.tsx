"use client"

import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import {
  BarChart3, Bot, Building2, ClipboardList, Copy, Inbox, Lightbulb, LogOut, PlusCircle, Search, Settings,
} from "lucide-react"

import { Button } from "@/components/ui/button"
import { apiFetch, hasRole, homeFor, signOut, type SessionUser } from "@/lib/api"
import { ROLE_LABELS } from "@/lib/format"
import { cn } from "@/lib/utils"
import { useSession } from "./use-session"

type Item = { href: string; label: string; icon: React.ElementType; show: (u: SessionUser) => boolean }
const NAV: Item[] = [
  { href: "/manager", label: "Review queue", icon: Inbox, show: (u) => hasRole(u, "REV", "SME", "DEP", "LDR") },
  { href: "/ideas", label: "Explore ideas", icon: Search, show: () => true },
  { href: "/employee", label: "My ideas", icon: ClipboardList, show: () => true },
  { href: "/submit", label: "Submit an idea", icon: PlusCircle, show: (u) => hasRole(u, "EMP") },
  { href: "/overlap", label: "Overlaps", icon: Copy, show: (u) => hasRole(u, "REV") },
  { href: "/delivery", label: "Portfolio & impact", icon: BarChart3, show: () => true },
  { href: "/company", label: "About the company", icon: Building2, show: () => true },
  { href: "/settings", label: "Admin settings", icon: Settings, show: (u) => hasRole(u, "ADM") },
]

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, ready } = useSession()
  const pathname = usePathname()
  const router = useRouter()
  const isLogin = pathname === "/" || pathname === "/accept" // public pages: sign-in and invitation
  const [demoMode, setDemoMode] = useState(false)

  useEffect(() => {
    apiFetch<{ demo_mode?: boolean }>("/api/health").then((h) => setDemoMode(!!h.demo_mode)).catch(() => {})
  }, [])

  useEffect(() => {
    if (ready && !user && !isLogin) router.replace("/")
  }, [ready, user, isLogin, router])

  if (isLogin) return <>{children}</>
  if (!ready || !user) return null

  const items = NAV.filter((i) => i.show(user))
  return (
    <div className="flex min-h-screen">
      <aside className="bg-sidebar border-sidebar-border sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r md:flex">
        <Link href={homeFor(user)} className="flex items-center gap-2 px-5 py-5">
          <div className="bg-primary text-primary-foreground grid size-8 place-items-center rounded-lg">
            <Lightbulb className="size-4" />
          </div>
          <div>
            <div className="font-semibold leading-tight">Innovexa</div>
            <div className="text-muted-foreground max-w-40 truncate text-xs" title={user.tenant_name ?? undefined}>{user.tenant_name ?? "Innovation platform"}</div>
          </div>
        </Link>
        <nav className="flex flex-1 flex-col gap-1 px-3">
          {items.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2 rounded-md px-3 py-2 text-sm transition-colors",
                pathname === href || pathname.startsWith(href + "/")
                  ? "bg-sidebar-accent text-accent-foreground font-medium"
                  : "text-sidebar-foreground hover:bg-sidebar-accent/60"
              )}
            >
              <Icon className="size-4" />
              {label}
            </Link>
          ))}
        </nav>
        <div className="border-sidebar-border border-t p-4">
          <div className="flex items-center gap-2 text-sm">
            <div className="bg-secondary text-secondary-foreground grid size-8 place-items-center rounded-full text-xs font-semibold">
              {user.name.split(" ").map((p) => p[0]).join("").slice(0, 2)}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate font-medium">{user.name}</div>
              <div className="text-muted-foreground truncate text-xs">
                {user.roles.filter((r) => r !== "EMP" || user.roles.length === 1).map((r) => ROLE_LABELS[r]).join(", ")} · {user.department}
              </div>
            </div>
            <Button
              variant="ghost"
              size="icon"
              title={user.password_login ? "Sign out" : "Switch user"}
              onClick={async () => {
                await signOut()
                router.replace("/")
              }}
            >
              <LogOut />
            </Button>
          </div>
          <div className="text-muted-foreground mt-3 flex items-center gap-1 text-[11px]">
            <Bot className="size-3" /> AI recommends. People decide.
          </div>
        </div>
      </aside>
      <main className="min-w-0 flex-1">
        {demoMode && !user.password_login && (
          <div role="status" className="border-b border-amber-200 bg-amber-50 px-6 py-1.5 text-xs text-amber-900">
            Demo mode: you picked a demo identity, which is not a real sign-in. Use fictional data only.
          </div>
        )}
        {/* Mobile nav */}
        <div className="flex gap-1 overflow-x-auto border-b px-3 py-2 md:hidden">
          {items.map(({ href, label }) => (
            <Link key={href} href={href} className={cn("whitespace-nowrap rounded px-2 py-1 text-xs", pathname.startsWith(href) && "bg-accent font-medium")}>{label}</Link>
          ))}
        </div>
        <div className="mx-auto max-w-6xl px-6 py-8">{children}</div>
      </main>
    </div>
  )
}
