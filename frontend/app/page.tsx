"use client"

import { useRouter } from "next/navigation"
import { useEffect, useMemo, useState } from "react"
import { Building2, Check, ShieldCheck } from "lucide-react"
import { BrandMark } from "@/components/brand"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { API_URL, apiFetch, homeFor, setSession, signOut, type SessionUser } from "@/lib/api"
import { ROLE_LABELS } from "@/lib/format"
import type { RoleCode, User } from "@/lib/types"

// Seeded fictional identities come from the backend (GET /api/users). The backend resolves
// roles from the id; picking a user here grants nothing by itself.
const GROUPS: { label: string; hint: string; match: (u: User) => boolean }[] = [
  { label: "Employees", hint: "Submit and track ideas", match: (u) => !has(u, "REV", "SME", "DEP", "LDR", "OWN", "ADM", "PLT") },
  { label: "Reviewers & specialists", hint: "Triage, department and SME reviews", match: (u) => has(u, "REV", "SME") && !has(u, "DEP", "LDR") },
  { label: "Approvers", hint: "Department heads and leadership", match: (u) => has(u, "DEP", "LDR") },
  { label: "Owners & admins", hint: "Delivery and company settings", match: (u) => !has(u, "REV", "SME", "DEP", "LDR") && has(u, "OWN", "ADM") },
  { label: "Platform operators", hint: "Create and manage companies", match: (u) => has(u, "PLT") },
]
const has = (u: User, ...r: RoleCode[]) => r.some((x) => u.roles.includes(x))

export default function LoginPage() {
  const router = useRouter()
  const [users, setUsers] = useState<User[] | null>(null)
  const [error, setError] = useState("")
  const [demoMode, setDemoMode] = useState<boolean | null>(null)
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [loginError, setLoginError] = useState("")
  const [busy, setBusy] = useState(false)
  const [picked, setCompany] = useState("")
  const companies = useMemo(() => {
    const m = new Map<string, { name: string; count: number; platform: boolean }>()
    for (const u of users ?? []) {
      const name = u.tenant_name ?? "Workspace"
      const c = m.get(name) ?? { name, count: 0, platform: u.roles.includes("PLT") }
      c.count += 1
      m.set(name, c)
    }
    return [...m.values()].sort((a, b) => Number(a.platform) - Number(b.platform) || a.name.localeCompare(b.name))
  }, [users])
  const company = picked || companies[0]?.name || ""

  useEffect(() => {
    // If the backend does not answer within 8 s, say so instead of silently hiding the demo list.
    const timer = setTimeout(() => setError((e) => e || "The backend is not responding"), 8000)
    apiFetch<{ demo_mode: boolean }>("/api/auth/config")
      .then((c) => {
        clearTimeout(timer)
        setError("")
        setDemoMode(c.demo_mode)
        // The picker lists every demo identity, so ask anonymously: with a remembered identity (or a
        // session cookie) the backend would answer with that person's own company only.
        if (c.demo_mode) fetch(`${API_URL}/api/users`, { cache: "no-store", credentials: "omit" })
          .then(async (r) => { if (!r.ok) throw new Error(`Could not load demo people (${r.status})`); setUsers(await r.json() as User[]) })
          .catch((e) => setError(e.message))
      })
      .catch((e) => { clearTimeout(timer); setError(e.message) })
    return () => clearTimeout(timer)
  }, [])

  const signIn = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setLoginError("")
    try {
      const u = await apiFetch<User>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) })
      const s: SessionUser = { id: u.id, name: u.name, department: u.department, roles: u.roles, title: u.title,
        tenant_name: u.tenant_name, password_login: true, tenant_status: (u as { tenant_status?: string }).tenant_status ?? null }
      setSession(s)
      router.push(homeFor(s))
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : "Sign-in failed")
    } finally {
      setBusy(false)
      setPassword("")
    }
  }

  const go = async (u: User) => {
    const s = { id: u.id, name: u.name, department: u.department, roles: u.roles, title: u.title, tenant_name: u.tenant_name }
    // End any password session first: its cookie always wins over the demo identity, so the app would show the
    // demo person's name while acting as the signed-in account (and showing that company's data).
    await signOut()
    setSession(s)
    router.push(homeFor(s))
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <aside className="hero-navy relative hidden overflow-hidden p-12 text-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        <div className="dot-grid pointer-events-none absolute inset-0 opacity-70" aria-hidden />
        <div className="relative"><BrandMark dark /></div>
        <div className="relative mt-auto max-w-md space-y-8">
          <div className="space-y-4">
            <h1 className="text-[44px] leading-[1.08] font-semibold">Turn ideas into measurable impact.</h1>
            <p className="text-lg text-white/75">Capture ideas, let AI prepare the evidence, decide with confidence and track the value delivered.</p>
          </div>
          <ol className="space-y-3">
            {[["Share", "Anyone describes an idea in their own words."], ["Assess", "AI scores it against company priorities, with reasons."], ["Decide & deliver", "Reviewers decide; owners track verified impact."]].map(([t, d], n) => (
              <li key={t} className="flex items-start gap-3 rounded-2xl border border-white/10 bg-white/[0.06] p-3.5">
                <span className="bg-brand text-navy grid size-7 shrink-0 place-items-center rounded-lg text-sm font-bold">{n + 1}</span>
                <span><span className="block font-semibold">{t}</span><span className="block text-sm text-white/70">{d}</span></span>
              </li>
            ))}
          </ol>
        </div>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/brand/symbol.svg" alt="" aria-hidden className="pointer-events-none absolute -right-24 -bottom-16 w-[420px] opacity-10" />
      </aside>

      <div className="flex flex-col items-center px-4 py-10 sm:px-8 lg:py-16">
        <div className="mb-8 lg:hidden"><BrandMark /></div>
        <div className="w-full max-w-sm">
          {error && (
            <Alert variant="destructive" className="mb-4">
              <AlertTitle>Cannot reach the server</AlertTitle>
              <AlertDescription>{error}. Is the backend running at {API_URL || "this server (/api)"}?</AlertDescription>
            </Alert>
          )}
          <h2 className="text-2xl font-semibold tracking-tight">Sign in to your company workspace</h2>
          <p className="text-muted-foreground mt-1 mb-6 text-sm">Your email decides which company opens. You only ever see your own company&apos;s data.</p>
          <form onSubmit={signIn} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="email">Work email</Label>
              <Input id="email" type="email" autoComplete="username" required value={email} className="h-11"
                onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" autoComplete="current-password" required value={password} className="h-11"
                onChange={(e) => setPassword(e.target.value)} />
            </div>
            {loginError && <p role="alert" className="text-destructive text-sm">{loginError}</p>}
            <Button type="submit" size="lg" className="h-11 w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
          </form>
          <p className="text-muted-foreground mt-4 text-xs">New here? Use the invitation link your admin sent you.</p>
        </div>

        {demoMode && (
          <div className="mt-12 w-full max-w-3xl">
            <div className="mb-4 flex items-center gap-3">
              <div className="h-px flex-1 bg-border" />
              <span className="text-muted-foreground text-xs font-medium tracking-wider uppercase">Or try a demo workspace</span>
              <div className="h-px flex-1 bg-border" />
            </div>
            {!users && !error && <p className="text-muted-foreground text-center text-sm">Loading…</p>}
            {users && (
              <>
                <h3 className="mb-2 text-sm font-semibold">1. Choose a company</h3>
                <div role="radiogroup" aria-label="Company workspace" className="mb-6 grid gap-2 sm:grid-cols-2">
                  {companies.map((c) => {
                    const active = c.name === company
                    return (
                      <button key={c.name} role="radio" aria-checked={active} onClick={() => setCompany(c.name)}
                        className={`focus-visible:ring-ring flex cursor-pointer items-center gap-3 rounded-2xl border p-3 text-left transition-colors focus-visible:ring-2 focus-visible:outline-none ${active ? "border-navy bg-navy text-white" : "bg-card hover:border-brand"}`}>
                        <span className={`flex size-10 shrink-0 items-center justify-center rounded-lg ${active ? "bg-white/15" : "bg-muted"}`}>
                          {c.platform ? <ShieldCheck className="size-5" aria-hidden /> : <Building2 className="size-5" aria-hidden />}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-semibold">{c.name}</span>
                          <span className={`block text-xs ${active ? "text-white/75" : "text-muted-foreground"}`}>
                            {c.platform ? "Runs Innovexa for all companies" : `Fictional demo company · ${c.count} people`}
                          </span>
                        </span>
                        {active && <Check className="size-4 shrink-0" aria-hidden />}
                      </button>
                    )
                  })}
                </div>
                <h3 className="mb-2 text-sm font-semibold">2. Sign in as someone at {company}</h3>
                <div className="space-y-5">
                  {GROUPS.map((g) => {
                    const list = users.filter((u) => u.tenant_name === company).filter(g.match)
                    if (!list.length) return null
                    return (
                      <section key={g.label}>
                        <h4 className="text-muted-foreground mb-2 text-xs font-medium">{g.label} · {g.hint}</h4>
                        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                          {list.map((u) => (
                            <button key={u.id} onClick={() => go(u)}
                              className="bg-card lift focus-visible:ring-ring flex cursor-pointer items-start gap-3 rounded-2xl border p-3 text-left focus-visible:ring-2 focus-visible:outline-none">
                              <span className="bg-navy grid size-9 shrink-0 place-items-center rounded-full text-xs font-semibold text-white" aria-hidden>{u.name.split(" ").map((p) => p[0]).join("").slice(0, 2)}</span>
                              <span className="min-w-0 flex-1">
                              <div className="text-sm font-medium">{u.name}</div>
                              <div className="text-muted-foreground truncate text-xs">{u.title ? `${u.title} · ` : ""}{u.department}</div>
                              <div className="mt-1.5 flex flex-wrap gap-1">
                                {u.roles.map((r) => (
                                  <Badge key={r} variant="neutral" className="text-[10px]">{ROLE_LABELS[r]}</Badge>
                                ))}
                              </div>
                              </span>
                            </button>
                          ))}
                        </div>
                      </section>
                    )
                  })}
                </div>
              </>
            )}
            <p className="text-muted-foreground mt-4 text-center text-xs">Demo identities are fictional and not a real sign-in.</p>
          </div>
        )}
        <p className="text-muted-foreground mt-6 text-center text-[11px]">
          Innovexa · build {process.env.NEXT_PUBLIC_BUILD_ID}
        </p>
      </div>
    </div>
  )
}
