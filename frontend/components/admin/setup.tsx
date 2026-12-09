"use client"

import Link from "next/link"
import { useCallback, useEffect, useState } from "react"
import { ArrowRight, Check, Rocket } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import { cn } from "@/lib/utils"

interface SetupView {
  tenant: { id: string; name: string; status: string; is_demo: boolean; activated_at: string | null; activated_by: string | null }
  checks: { key: string; label: string; required: boolean; done: boolean; hint: string }[]
  ready: boolean
}

const STATUS: Record<string, { label: string; v: "warning" | "success" | "danger" }> = {
  pending_setup: { label: "Being set up", v: "warning" }, active: { label: "Live", v: "success" }, suspended: { label: "Suspended", v: "danger" },
}
const GO: Record<string, { href: string; cta: string }> = {
  profile: { href: "/settings?tab=company", cta: "Edit profile" },
  departments: { href: "/settings?tab=company", cta: "Add departments" },
  policy: { href: "/settings?tab=policy", cta: "Review policy" },
  approvers: { href: "/settings?tab=people", cta: "Assign approver" },
  reviewers: { href: "/settings?tab=people", cta: "Assign reviewer" },
  employees: { href: "/settings?tab=people", cta: "Invite people" },
}

/** Guided setup: each step links to where it is done; launch opens the workspace to everyone. */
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
  const done = checks.filter((c) => c.done).length
  const st = STATUS[tenant.status] ?? { label: tenant.status, v: "warning" as const }

  return (
    <div className="space-y-4">
      <Card className="gap-4">
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-lg font-semibold">{tenant.name}</span>
            <Badge variant={st.v}>{st.label}</Badge>
            {tenant.is_demo && <Badge variant="neutral">Fictional demo</Badge>}
          </div>
          <div className="flex items-center gap-3">
            <Progress value={(done / checks.length) * 100} className="h-2 max-w-sm" />
            <span className="text-muted-foreground text-sm tabular-nums">{done} of {checks.length} steps done</span>
          </div>
          {(pending || tenant.activated_at) && <p className="text-muted-foreground text-sm">
            {pending ? "Only admins can sign in until you launch." : `Live since ${fmtDate(tenant.activated_at!)}. Open steps can still be finished.`}
          </p>}
        </CardContent>
      </Card>

      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}

      <ol className="bg-card divide-y rounded-xl border shadow-xs">
        {checks.map((c, n) => (
          <li key={c.key} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
            <span className={cn("grid size-8 shrink-0 place-items-center rounded-full text-sm font-semibold",
              c.done ? "bg-success text-white" : "bg-muted text-navy")} aria-hidden>
              {c.done ? <Check className="size-4" /> : n + 1}
            </span>
            <div className="min-w-0 flex-1">
              <div className={cn("text-sm font-medium", c.done && "text-muted-foreground")}>
                {c.label}{!c.required && <span className="text-muted-foreground font-normal"> · optional</span>}
                <span className="sr-only">{c.done ? " (done)" : " (to do)"}</span>
              </div>
              {!c.done && <div className="text-muted-foreground text-xs">{c.hint}</div>}
            </div>
            {GO[c.key] && (
              <Button asChild size="sm" variant={c.done ? "ghost" : "outline"} className="self-start sm:self-auto">
                <Link href={GO[c.key].href}>{c.done ? "Edit" : GO[c.key].cta} <ArrowRight /></Link>
              </Button>
            )}
          </li>
        ))}
      </ol>

      {pending && (
        <div className="flex flex-wrap items-center gap-3">
          <Button size="lg" disabled={!ready || busy} onClick={async () => {
            setBusy(true); setError("")
            try { await apiFetch("/api/tenant/launch", { method: "POST" }); load() }
            catch (e) { setError(e instanceof Error ? e.message : "Launch failed") }
            finally { setBusy(false) }
          }}><Rocket /> Launch workspace</Button>
          {!ready && <span className="text-muted-foreground text-sm">Finish the required steps first.</span>}
        </div>
      )}
    </div>
  )
}
