"use client"

import { useCallback, useEffect, useState } from "react"
import { CheckCircle2, CircleDashed, Rocket } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"

interface SetupView {
  tenant: { id: string; name: string; status: string; is_demo: boolean; activated_at: string | null; activated_by: string | null }
  checks: { key: string; label: string; required: boolean; done: boolean; hint: string }[]
  ready: boolean
}

const STATUS_LABEL: Record<string, string> = { pending_setup: "Being set up", active: "Live", suspended: "Suspended" }

/** Setup checklist and explicit launch. Seeded values never count as confirmed. */
export function SetupCard() {
  const [view, setView] = useState<SetupView | null>(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => {
    apiFetch<SetupView>("/api/tenant/setup").then(setView).catch((e) => setError(e.message))
  }, [])
  useEffect(load, [load])

  if (!view) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  const { tenant, checks, ready } = view
  const pending = tenant.status === "pending_setup"

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {tenant.name}
          <Badge variant="outline">{STATUS_LABEL[tenant.status] ?? tenant.status}</Badge>
          {tenant.is_demo && <Badge variant="outline">Fictional demo</Badge>}
        </CardTitle>
        <CardDescription>
          {pending
            ? "Only administrators can sign in until you launch. Starting values are examples, so each required item needs a deliberate save by an administrator."
            : tenant.activated_at ? `Launched ${fmtDate(tenant.activated_at)} by ${tenant.activated_by}.` : "This workspace is live."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        <ul className="space-y-2">
          {checks.map((c) => (
            <li key={c.key} className="flex gap-2">
              {c.done ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-600" />
                : <CircleDashed className="text-muted-foreground mt-0.5 size-4 shrink-0" />}
              <div>
                <div className="text-sm">{c.label} {!c.required && <span className="text-muted-foreground text-xs">(recommended)</span>}</div>
                {!c.done && <div className="text-muted-foreground text-xs">{c.hint}</div>}
              </div>
            </li>
          ))}
        </ul>
      </CardContent>
      {pending && (
        <CardFooter>
          <Button disabled={!ready || busy} onClick={async () => {
            setBusy(true); setError("")
            try { await apiFetch("/api/tenant/launch", { method: "POST" }); load() }
            catch (e) { setError(e instanceof Error ? e.message : "Launch failed") }
            finally { setBusy(false) }
          }}><Rocket /> Launch workspace</Button>
          {!ready && <span className="text-muted-foreground ml-3 text-xs">Finish the required items first.</span>}
        </CardFooter>
      )}
    </Card>
  )
}
