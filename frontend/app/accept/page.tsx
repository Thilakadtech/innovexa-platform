"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { Suspense, useEffect, useState } from "react"
import { Lightbulb } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { apiFetch, homeFor, setSession, type SessionUser } from "@/lib/api"
import type { User } from "@/lib/types"

interface Invite { name: string; email: string; tenant_name: string; password_min_length: number }

/** Invitation link: the invited person chooses a password and is signed in. */
function AcceptInvite() {
  const params = useSearchParams()
  const router = useRouter()
  const token = params.get("token") ?? ""
  const [invite, setInvite] = useState<Invite | null>(null)
  const [error, setError] = useState("")
  const [pw, setPw] = useState("")
  const [pw2, setPw2] = useState("")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!token) return
    apiFetch<Invite>(`/api/auth/invite?token=${encodeURIComponent(token)}`).then(setInvite).catch((e) => setError(e.message))
  }, [token])

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (pw !== pw2) return setError("The two passwords do not match")
    setBusy(true)
    setError("")
    try {
      const u = await apiFetch<User & { tenant_status: string }>("/api/auth/accept", {
        method: "POST", body: JSON.stringify({ token, password: pw }),
      })
      const s: SessionUser = { id: u.id, name: u.name, department: u.department, roles: u.roles, title: u.title,
        tenant_name: u.tenant_name, password_login: true, tenant_status: (u as { tenant_status?: string }).tenant_status ?? null }
      setSession(s)
      router.push(homeFor(s))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept the invitation")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>{invite ? `Join ${invite.tenant_name}` : "Accept your invitation"}</CardTitle>
        <CardDescription>{invite ? `Welcome, ${invite.name}. Choose a password for ${invite.email}.` : "Checking your link…"}</CardDescription>
      </CardHeader>
      <CardContent>
        {(!token || (error && !invite)) && (
          <Alert variant="destructive"><AlertDescription>{error || "This link is missing its code."}</AlertDescription></Alert>
        )}
        {invite && (
          <form onSubmit={submit} className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="pw">New password</Label>
              <Input id="pw" type="password" autoComplete="new-password" required minLength={invite.password_min_length}
                value={pw} onChange={(e) => setPw(e.target.value)} />
              <p className="text-muted-foreground text-xs">
                At least {invite.password_min_length} characters, with upper and lower case letters and a number.
              </p>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="pw2">Repeat password</Label>
              <Input id="pw2" type="password" autoComplete="new-password" required value={pw2} onChange={(e) => setPw2(e.target.value)} />
            </div>
            {error && <p role="alert" className="text-destructive text-sm">{error}</p>}
            <Button type="submit" className="w-full" disabled={busy}>{busy ? "Saving…" : "Set password and sign in"}</Button>
          </form>
        )}
      </CardContent>
    </Card>
  )
}

export default function AcceptPage() {
  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-b from-blue-50 to-background px-4 py-10">
      <div className="flex w-full max-w-md flex-col items-center gap-4">
        <div className="flex items-center gap-2">
          <div className="bg-primary text-primary-foreground grid size-9 place-items-center rounded-xl"><Lightbulb className="size-4" /></div>
          <span className="text-lg font-semibold">Innovexa</span>
        </div>
        <Suspense fallback={null}><AcceptInvite /></Suspense>
      </div>
    </div>
  )
}
