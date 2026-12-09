"use client"

import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import { Lightbulb } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { API_URL, apiFetch, homeFor, setSession } from "@/lib/api"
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

  useEffect(() => {
    apiFetch<User[]>("/api/users").then(setUsers).catch((e) => setError(e.message))
  }, [])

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
        <Card>
          <CardHeader>
            <CardTitle>Sign in as a demo user</CardTitle>
            <CardDescription>
              Fictional seeded identities. Permissions are checked by the server for every action, so each person only
              sees and does what their role allows.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {error && (
              <Alert variant="destructive">
                <AlertTitle>Cannot reach the backend</AlertTitle>
                <AlertDescription>{error}. Is it running at {API_URL}?</AlertDescription>
              </Alert>
            )}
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
        </Card>
      </div>
    </div>
  )
}
