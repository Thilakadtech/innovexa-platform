"use client"

import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useCallback, useEffect, useState } from "react"
import { ArrowLeft, ArrowRight, Check, CheckCircle2, PartyPopper, Rocket } from "lucide-react"

import { CompanyProfileCard } from "@/components/admin/company-profile"
import { DepartmentsCard } from "@/components/admin/departments"
import { PeopleCard } from "@/components/admin/people"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { apiFetch, getSession, setSession } from "@/lib/api"
import { fmtDate } from "@/lib/format"
import { cn } from "@/lib/utils"

interface SetupView {
  tenant: { id: string; name: string; status: string; is_demo: boolean; activated_at: string | null; activated_by: string | null }
  checks: { key: string; label: string; required: boolean; done: boolean; hint: string }[]
  ready: boolean
}

/** The wizard's steps. Each one shows the real settings screen inline, so nothing is set up twice. */
const STEPS: { key: string; title: string; sub: string; checks: string[] }[] = [
  { key: "profile", title: "Describe your company", sub: "What you do, your products and clients, and your strategic priorities. The AI judges every idea against this.", checks: ["profile"] },
  { key: "departments", title: "Departments", sub: "Where ideas come from and who reviews them.", checks: ["departments"] },
  { key: "policy", title: "Approval policy", sub: "The budget above which ideas also need leadership approval.", checks: ["policy"] },
  { key: "people", title: "People & roles", sub: "Invite your people and set who each person reports to: their manager reviews and approves their ideas.", checks: ["approvers", "reviewers", "managers", "employees"] },
  { key: "launch", title: "Launch", sub: "Check everything is in place, then open the workspace to everyone.", checks: [] },
]

/** First-time setup as a step-by-step wizard (Describe your company, then Next, Next, Launch).
 *  It only appears while the workspace is being set up; after launch everything lives under Company profile and Settings. */
export function SetupCard({ policy }: { policy: React.ReactNode }) {
  const router = useRouter()
  const params = useSearchParams()
  const [view, setView] = useState<SetupView | null>(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [launched, setLaunched] = useState(false)
  const stepKey = params.get("step") ?? "profile"
  const index = Math.max(0, STEPS.findIndex((s) => s.key === stepKey))
  const step = STEPS[index]

  const load = useCallback(() => {
    apiFetch<SetupView>("/api/tenant/setup").then(setView).catch((e) => setError(e.message))
  }, [])
  useEffect(load, [load, index])

  const go = (i: number) => {
    router.push(`/settings?tab=setup&step=${STEPS[i].key}`, { scroll: false })
    window.scrollTo({ top: 0, behavior: "smooth" })
  }

  if (!view) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  const { tenant, checks, ready } = view
  const done = (keys: string[]) => keys.every((k) => checks.find((c) => c.key === k)?.done !== false)
  const stepDone = (s: (typeof STEPS)[number]) => s.key === "launch" ? tenant.status !== "pending_setup" : done(s.checks.filter((k) => checks.find((c) => c.key === k)?.required))

  if (launched || tenant.status !== "pending_setup") {
    return (
      <Card>
        <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
          <span className="bg-success/15 text-success grid size-12 place-items-center rounded-full">{launched ? <PartyPopper className="size-6" /> : <CheckCircle2 className="size-6" />}</span>
          <div className="text-lg font-semibold">{launched ? `${tenant.name} is live` : `${tenant.name} is already live`}</div>
          <p className="text-muted-foreground max-w-md text-sm">
            {launched ? "Everyone you invited can now sign in and share ideas." : tenant.activated_at ? `Launched ${fmtDate(tenant.activated_at)}.` : "This workspace is open to everyone."}{" "}
            From now on, change anything under Company profile, People & roles, Approval policy and AI model.
          </p>
          <div className="flex flex-wrap justify-center gap-2">
            <Button asChild><Link href="/settings?tab=company">Company profile</Link></Button>
            <Button asChild variant="outline"><Link href="/settings?tab=people">People & roles</Link></Button>
          </div>
        </CardContent>
      </Card>
    )
  }

  const launch = async () => {
    setBusy(true); setError("")
    try {
      await apiFetch("/api/tenant/launch", { method: "POST" })
      const u = getSession()
      if (u) setSession({ ...u, tenant_status: "active" })
      setLaunched(true)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Launch failed")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      {/* Stepper */}
      <ol className="bg-card grid gap-1 rounded-2xl border p-2 shadow-xs sm:grid-cols-5" aria-label="Setup steps">
        {STEPS.map((s, i) => {
          const ok = stepDone(s)
          const current = i === index
          return (
            <li key={s.key}>
              <button type="button" onClick={() => go(i)} aria-current={current ? "step" : undefined}
                className={cn("flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm transition-colors",
                  current ? "bg-navy text-white" : "hover:bg-muted")}>
                <span className={cn("grid size-6 shrink-0 place-items-center rounded-full text-xs font-semibold",
                  ok ? "bg-success text-white" : current ? "bg-white text-navy" : "bg-muted text-navy")}>
                  {ok ? <Check className="size-3.5" /> : i + 1}
                </span>
                <span className="truncate font-medium">{s.title}</span>
              </button>
            </li>
          )
        })}
      </ol>

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground text-sm">Step {index + 1} of {STEPS.length}</span>
        <Badge variant="warning">Being set up</Badge>
        <span className="text-muted-foreground text-sm">Only admins can sign in until you launch.</span>
      </div>
      <div>
        <h2 className="text-navy text-xl font-semibold">{step.title}</h2>
        <p className="text-muted-foreground text-sm">{step.sub}</p>
      </div>

      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}

      {step.key === "profile" && <CompanyProfileCard editable />}
      {step.key === "departments" && <DepartmentsCard />}
      {step.key === "policy" && policy}
      {step.key === "people" && <PeopleCard />}
      {step.key === "launch" && (
        <ol className="bg-card divide-y rounded-xl border shadow-xs">
          {checks.map((c) => {
            const at = STEPS.findIndex((s) => s.checks.includes(c.key))
            return (
              <li key={c.key} className="flex items-center gap-3 p-4">
                <span className={cn("grid size-7 shrink-0 place-items-center rounded-full", c.done ? "bg-success text-white" : "bg-muted text-navy")}>
                  {c.done ? <Check className="size-4" /> : "!"}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium">{c.label}{!c.required && <span className="text-muted-foreground font-normal"> · optional</span>}</div>
                  {!c.done && <div className="text-muted-foreground text-xs">{c.hint}</div>}
                </div>
                {!c.done && at >= 0 && <Button size="sm" variant="outline" onClick={() => go(at)}>Fix <ArrowRight /></Button>}
              </li>
            )
          })}
        </ol>
      )}

      {/* Back / Next */}
      <div className="bg-background/95 sticky bottom-0 z-10 -mx-1 flex items-center justify-between gap-3 border-t px-1 py-3 backdrop-blur">
        <Button variant="outline" onClick={() => go(index - 1)} disabled={index === 0}><ArrowLeft /> Back</Button>
        {step.key !== "launch" ? (
          <div className="flex items-center gap-3">
            {!stepDone(step) && <span className="text-muted-foreground hidden text-sm sm:inline">You can come back to this step.</span>}
            <Button onClick={() => go(index + 1)}>Next: {STEPS[index + 1].title} <ArrowRight /></Button>
          </div>
        ) : (
          <div className="flex items-center gap-3">
            {!ready && <span className="text-muted-foreground hidden text-sm sm:inline">Finish the required steps first.</span>}
            <Button size="lg" disabled={!ready || busy} onClick={launch}><Rocket /> Launch workspace</Button>
          </div>
        )}
      </div>
    </div>
  )
}
