"use client"

import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import { Lightbulb } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { API_URL, apiFetch, homeFor, setSession, type SessionUser } from "@/lib/api"
import { ROLE_LABELS } from "@/lib/format"
import type { RoleCode, User } from "@/lib/types"

// Seeded fictional identities come from the backend (GET /api/users). The backend resolves
// roles from the id; picking a user here grants nothing by itself.
const GROUPS: { label: string; hint: string; match: (u: User) => boolean }[] = [
  { label: "Employees", hint: "Submit and track ideas", match: (u) => u.roles.length === 1 && u.roles[0] === "EMP" },
  { label: "Reviewers & specialists", hint: "Triage, department and SME reviews", match: (u) => has(u, "REV", "SME") && !has(u, "DEP", "LDR") },
  { label: "Approvers", hint: "Department heads and leadership", match: (u) => has(u, "DEP", "LDR") },
  { label: "Owners & admin", hint: "Delivery, policy and AI settings", match: (u) => !has(u, "REV", "SME", "DEP", "LDR") && has(u, "OWN", "ADM") },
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

  useEffect(() => {
    // If the backend does not answer within 8 s, say so instead of silently hiding the demo list.
    const timer = setTimeout(() => setError((e) => e || "The backend is not responding"), 8000)
    apiFetch<{ demo_mode: boolean }>("/api/auth/config")
      .then((c) => {
        clearTimeout(timer)
        setError("")
        setDemoMode(c.demo_mode)
        if (c.demo_mode) apiFetch<User[]>("/api/users").then(setUsers).catch((e) => setError(e.message))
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
        tenant_name: u.tenant_name, password_login: true }
      setSession(s)
      router.push(homeFor(s))
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : "Sign-in failed")
    } finally {
      setBusy(false)
      setPassword("")
    }
  }

  const go = (u: User) => {
    const s = { id: u.id, name: u.name, department: u.department, roles: u.roles, title: u.title, tenant_name: u.tenant_name }
    setSession(s)
    router.push(homeFor(s))
  }

  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-b from-indigo-50 to-background px-4 py-10">
      <div className="w-full max-w-4xl">
        <div className="mb-6 flex items-center justify-center gap-2">
          <div className="bg-primary text-primary-foreground grid size-10 place-items-center rounded-xl">
            <Lightbulb className="size-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold">Innovexa</h1>
            <p className="text-muted-foreground text-sm">AI recommends. People decide. Teams implement. The organisation measures value.</p>
          </div>
        </div>
        {error && (
          <Alert variant="destructive" className="mb-4">
            <AlertTitle>Cannot reach the backend</AlertTitle>
            <AlertDescription>{error}. Is it running at {API_URL}?</AlertDescription>
          </Alert>
        )}
        <Card className="mx-auto mb-6 max-w-md">
          <CardHeader>
            <CardTitle>Sign in</CardTitle>
            <CardDescription>Use the email and password your administrator gave you.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={signIn} className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="email">Email</Label>
                <Input id="email" type="email" autoComplete="username" required value={email}
                  onChange={(e) => setEmail(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" autoComplete="current-password" required value={password}
                  onChange={(e) => setPassword(e.target.value)} />
              </div>
              {loginError && <p role="alert" className="text-destructive text-sm">{loginError}</p>}
              <Button type="submit" className="w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
            </form>
          </CardContent>
        </Card>
        {demoMode && <Card>
          <CardHeader>
            <CardTitle>Or try a demo user</CardTitle>
            <CardDescription>
              Fictional seeded identities. Permissions are checked by the server for every action, so each person only
              sees and does what their role allows.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <Alert>
              <AlertDescription>Demo mode: these identities are fictional and are not a real sign-in.</AlertDescription>
            </Alert>
            {!users && !error && <p className="text-muted-foreground text-sm">Loading users…</p>}
            {users && GROUPS.map((g) => {
              const list = users.filter(g.match)
              if (!list.length) return null
              return (
                <div key={g.label}>
                  <div className="mb-2 flex items-baseline gap-2">
                    <h2 className="text-sm font-semibold">{g.label}</h2>
                    <span className="text-muted-foreground text-xs">{g.hint}</span>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {list.map((u) => (
                      <button key={u.id} onClick={() => go(u)}
                        className="hover:border-primary hover:bg-accent cursor-pointer rounded-lg border p-3 text-left transition-colors">
                        <div className="text-sm font-medium">{u.name}</div>
                        <div className="text-muted-foreground text-xs">{u.title} · {u.department}</div>
                        <div className="mt-1.5 flex flex-wrap gap-1">
                          {u.roles.filter((r) => r !== "EMP" || u.roles.length === 1).map((r) => (
                            <Badge key={r} variant="outline" className="px-1.5 py-0 text-[10px]">
                              {ROLE_LABELS[r]}{r === "SME" && u.sme_area ? ` · ${u.sme_area}` : ""}
                            </Badge>
                          ))}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )
            })}
          </CardContent>
        </Card>}
      </div>
    </div>
  )
}
