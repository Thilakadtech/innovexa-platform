"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import {
  ArrowRight, CheckCircle2, CircleDashed, ClipboardList, Flag, Inbox, Lightbulb, Plus, Rocket, Scale, Target,
} from "lucide-react"

import { PageHeader } from "@/components/page-header"
import { StatTile } from "@/components/stat-tile"
import { StatusBadge } from "@/components/status-badge"
import { useSession } from "@/components/use-session"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { apiFetch, hasRole } from "@/lib/api"
import { deliveryApi, type Initiative } from "@/lib/delivery"
import { STATUS_HELP, fmtDate } from "@/lib/format"
import type { IdeaSummary, Meta } from "@/lib/types"

interface SetupView {
  tenant: { name: string; status: string }
  checks: { key: string; label: string; required: boolean; done: boolean }[]
  ready: boolean
}

const ACTION_LABEL: Record<string, string> = { triage: "Triage", review: "Review", decide: "Decide", revise: "Update" }

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"
}

function IdeaRow({ i, action, by }: { i: IdeaSummary; action?: string | null; by?: boolean }) {
  return (
    <li>
      <Link href={`/ideas/${i.id}`} className="hover:bg-muted/60 focus-visible:ring-ring flex items-center gap-3 rounded-lg px-3 py-2.5 focus-visible:ring-2 focus-visible:outline-none">
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{i.title}</div>
          <div className="text-muted-foreground truncate text-xs">{by ? `${i.submitter} · ${i.department} · ${fmtDate(i.created_at)}` : `${i.id} · ${i.department} · ${STATUS_HELP[i.status]}`}</div>
        </div>
        {action ? <span className="bg-accent text-navy rounded-full px-2.5 py-0.5 text-xs font-medium">{ACTION_LABEL[action] ?? action}</span>
          : <StatusBadge status={i.status} className="hidden sm:inline-flex" />}
        <ArrowRight className="text-muted-foreground size-4 shrink-0" />
      </Link>
    </li>
  )
}

function Empty({ icon: Icon, text, cta }: { icon: React.ElementType; text: string; cta?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 py-8 text-center">
      <span className="bg-muted text-muted-foreground grid size-11 place-items-center rounded-full"><Icon className="size-5" /></span>
      <p className="text-muted-foreground text-sm">{text}</p>
      {cta}
    </div>
  )
}

export default function HomePage() {
  const { user } = useSession()
  const [ideas, setIdeas] = useState<IdeaSummary[] | null>(null)
  const [mine, setMine] = useState<IdeaSummary[] | null>(null)
  const [setup, setSetup] = useState<SetupView | null>(null)
  const [inits, setInits] = useState<Initiative[] | null>(null)
  const [recent, setRecent] = useState<IdeaSummary[] | null>(null)
  const [meta, setMeta] = useState<Meta | null>(null)

  const reviewer = hasRole(user, "REV", "SME", "DEP", "LDR")
  const admin = hasRole(user, "ADM")
  const owner = hasRole(user, "OWN")

  useEffect(() => {
    if (!user) return
    if (hasRole(user, "EMP")) apiFetch<IdeaSummary[]>("/api/ideas?mine=true").then(setMine).catch(() => setMine([]))
    if (reviewer) apiFetch<IdeaSummary[]>("/api/ideas").then(setIdeas).catch(() => setIdeas([]))
    if (admin) apiFetch<SetupView>("/api/tenant/setup").then(setSetup).catch(() => {})
    if (hasRole(user, "EMP") && !reviewer) {
      apiFetch<IdeaSummary[]>("/api/ideas").then((r) => setRecent(r.filter((i) => i.submitter_id !== user.id).slice(0, 5))).catch(() => setRecent([]))
      apiFetch<Meta>("/api/meta").then(setMeta).catch(() => {})
    }
    if (owner) deliveryApi.initiatives().then((r) => setInits(r.filter((x) => x.owner_id === user.id))).catch(() => setInits([]))
  }, [user, reviewer, admin, owner])

  if (!user) return null
  const first = user.name.split(" ")[0]
  const todo = (ideas ?? []).filter((i) => i.my_action && i.my_action !== "revise")
  const revise = (mine ?? []).filter((i) => i.status === "Needs Revision")
  const inReview = (mine ?? []).filter((i) => ["Submitted", "Under Review", "Decision Pending"].includes(i.status)).length
  const approved = (mine ?? []).filter((i) => ["Approved", "In Implementation", "Implemented", "Impact Verified", "Closed"].includes(i.status)).length
  const done = setup?.checks.filter((c) => c.done).length ?? 0
  const total = setup?.checks.length ?? 0
  const pending = setup?.tenant.status === "pending_setup"

  return (
    <div className="space-y-6">
      <PageHeader title={`${greeting()}, ${first}`} sub={user.tenant_name ?? undefined} />

      {admin && setup && pending && (
        <Card className="border-orange-200 bg-gradient-to-br from-[#FFF1E8] to-white">
          <CardContent className="flex flex-col gap-4 sm:flex-row sm:items-center">
            <span className="bg-brand text-navy grid size-11 shrink-0 place-items-center rounded-xl"><Rocket className="size-5" /></span>
            <div className="min-w-0 flex-1 space-y-2">
              <div className="font-semibold">Finish setting up {setup.tenant.name}</div>
              <div className="flex items-center gap-3">
                <Progress value={total ? (done / total) * 100 : 0} className="h-2 max-w-xs" />
                <span className="text-muted-foreground text-sm tabular-nums">{done} of {total} done</span>
              </div>
            </div>
            <Button asChild><Link href="/settings">Continue setup <ArrowRight /></Link></Button>
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {reviewer && <StatTile icon={Inbox} tone="brand" label="Needs your action" value={ideas ? todo.length : "–"} href="/manager" />}
        {hasRole(user, "EMP") && <StatTile icon={Lightbulb} label="My ideas" value={mine ? mine.length : "–"} href="/employee" />}
        {hasRole(user, "EMP") && <StatTile icon={Scale} label="In review" value={mine ? inReview : "–"} href="/employee?group=review" />}
        {hasRole(user, "EMP") && <StatTile icon={Flag} tone="warning" label="Need your update" value={mine ? revise.length : "–"} href="/employee?group=revise" />}
        {hasRole(user, "EMP") && !reviewer && <StatTile icon={CheckCircle2} tone="teal" label="Approved" value={mine ? approved : "–"} href="/employee?group=approved" />}
        {owner && <StatTile icon={Target} tone="teal" label="My initiatives" value={inits ? inits.length : "–"} href="/delivery" />}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {reviewer && (
          <Card className="gap-2">
            <CardHeader className="flex flex-row items-center justify-between"><CardTitle>Needs your action</CardTitle>
              <Button asChild variant="ghost" size="sm"><Link href="/manager">Review queue <ArrowRight /></Link></Button></CardHeader>
            <CardContent className="px-3">
              {!ideas ? <Skeleton className="mx-3 h-24" /> : todo.length ? <ul>{todo.slice(0, 6).map((i) => <IdeaRow key={i.id} i={i} action={i.my_action} />)}</ul>
                : <Empty icon={CheckCircle2} text="You're all caught up." />}
            </CardContent>
          </Card>
        )}
        {hasRole(user, "EMP") && (
          <Card className="gap-2">
            <CardHeader className="flex flex-row items-center justify-between"><CardTitle>My ideas</CardTitle>
              <Button asChild variant="ghost" size="sm"><Link href="/employee">See all <ArrowRight /></Link></Button></CardHeader>
            <CardContent className="px-3">
              {!mine ? <Skeleton className="mx-3 h-24" /> : mine.length
                ? <ul>{[...revise, ...mine.filter((i) => i.status !== "Needs Revision")].slice(0, 6).map((i) =>
                    <IdeaRow key={i.id} i={i} action={i.status === "Needs Revision" ? "revise" : null} />)}</ul>
                : <Empty icon={Lightbulb} text="Got a way to save time, cut cost or grow revenue? Share it." cta={<Button asChild size="sm"><Link href="/submit"><Plus /> Submit an idea</Link></Button>} />}
            </CardContent>
          </Card>
        )}
        {owner && (
          <Card className="gap-2">
            <CardHeader className="flex flex-row items-center justify-between"><CardTitle>My initiatives</CardTitle>
              <Button asChild variant="ghost" size="sm"><Link href="/delivery">Portfolio <ArrowRight /></Link></Button></CardHeader>
            <CardContent className="px-3">
              {!inits ? <Skeleton className="mx-3 h-24" /> : inits.length ? (
                <ul>{inits.slice(0, 6).map((x) => (
                  <li key={x.id}><Link href={`/delivery/${x.id}`} className="hover:bg-muted/60 flex items-center gap-3 rounded-lg px-3 py-2.5">
                    <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{x.title}</div>
                      <div className="text-muted-foreground text-xs">{x.milestones_summary.done}/{x.milestones_summary.total} milestones{x.milestones_summary.next && ` · next: ${x.milestones_summary.next.title}`}</div></div>
                    <ArrowRight className="text-muted-foreground size-4" /></Link></li>))}</ul>
              ) : <Empty icon={ClipboardList} text="No initiatives assigned to you." />}
            </CardContent>
          </Card>
        )}
        {recent && recent.length > 0 && (
          <Card className="gap-2">
            <CardHeader className="flex flex-row items-center justify-between"><CardTitle>New from colleagues</CardTitle>
              <Button asChild variant="ghost" size="sm"><Link href="/ideas">Explore <ArrowRight /></Link></Button></CardHeader>
            <CardContent className="px-3">
              <ul>{recent.map((i) => <IdeaRow key={i.id} i={i} by />)}</ul>
            </CardContent>
          </Card>
        )}
        {meta && meta.strategic_priorities.length > 0 && hasRole(user, "EMP") && !reviewer && (
          <Card className="gap-2">
            <CardHeader className="flex flex-row items-center justify-between"><CardTitle>What the company is focusing on</CardTitle>
              <Button asChild variant="ghost" size="sm"><Link href="/company">About <ArrowRight /></Link></Button></CardHeader>
            <CardContent>
              <p className="text-muted-foreground mb-3 text-sm">Ideas that help with these score higher on strategic fit.</p>
              <ul className="flex flex-wrap gap-2">{meta.strategic_priorities.map((p) => (
                <li key={p.id} title={p.detail ?? undefined} className="bg-secondary text-secondary-foreground rounded-full px-3 py-1 text-xs font-medium">{p.label}</li>))}</ul>
            </CardContent>
          </Card>
        )}
        {admin && setup && (
          <Card className="gap-2">
            <CardHeader className="flex flex-row items-center justify-between"><CardTitle>Workspace setup</CardTitle>
              <Button asChild variant="ghost" size="sm"><Link href="/settings">Admin <ArrowRight /></Link></Button></CardHeader>
            <CardContent>
              <ul className="space-y-2">{setup.checks.map((c) => (
                <li key={c.key} className="flex items-center gap-2 text-sm">
                  {c.done ? <CheckCircle2 className="text-success size-4" /> : <CircleDashed className="text-muted-foreground size-4" />}
                  <span className={c.done ? "text-muted-foreground" : ""}>{c.label}</span>
                </li>))}</ul>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  )
}
