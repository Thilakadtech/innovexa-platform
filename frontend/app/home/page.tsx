"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import {
  ArrowRight, ArrowUpRight, CheckCircle2, CircleDashed, ClipboardList, Lightbulb, PartyPopper, Rocket, Sparkles, Target,
} from "lucide-react"

import { StatusBadge } from "@/components/status-badge"
import { useSession } from "@/components/use-session"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { apiFetch, hasRole } from "@/lib/api"
import { deliveryApi, type Initiative } from "@/lib/delivery"
import { STATUS_HELP, fmtDate } from "@/lib/format"
import type { IdeaStatus, IdeaSummary, Meta } from "@/lib/types"
import { cn } from "@/lib/utils"

interface SetupView {
  tenant: { name: string; status: string }
  checks: { key: string; label: string; required: boolean; done: boolean }[]
  ready: boolean
}

const ACTION_LABEL: Record<string, string> = { triage: "Triage", review: "Review", decide: "Decide", revise: "Update" }
const REVIEW: IdeaStatus[] = ["Submitted", "Under Review", "Decision Pending"]
const WON: IdeaStatus[] = ["Approved", "In Implementation", "Implemented", "Impact Verified", "Closed"]
/** Where an idea is on its way, as 1..5 (the same phases as the idea page). */
const PHASE: Partial<Record<IdeaStatus, number>> = {
  Submitted: 1, "Under Review": 2, "Needs Revision": 2, "Decision Pending": 3, Approved: 4, "In Implementation": 4,
  Implemented: 5, "Impact Verified": 5, Closed: 5,
}

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"
}

function Phases({ s }: { s: IdeaStatus }) {
  const n = PHASE[s] ?? 0
  return (
    <span className="flex gap-1" aria-label={`Step ${n} of 5`}>
      {[1, 2, 3, 4, 5].map((i) => <span key={i} className={cn("h-1.5 w-4 rounded-full", i <= n ? (n >= 4 ? "bg-teal" : "bg-navy") : "bg-muted")} />)}
    </span>
  )
}

function Row({ i, action, by, phases }: { i: IdeaSummary; action?: string | null; by?: boolean; phases?: boolean }) {
  return (
    <li>
      <Link href={`/ideas/${i.id}`} className="hover:bg-muted/70 focus-visible:ring-ring group flex items-center gap-3 rounded-xl px-3 py-3 focus-visible:ring-2 focus-visible:outline-none">
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{i.title}</div>
          <div className="text-muted-foreground mt-0.5 flex items-center gap-2 truncate text-xs">
            {phases && <Phases s={i.status} />}
            <span className="truncate">{by ? `${i.submitter} · ${i.department} · ${fmtDate(i.created_at)}` : `${i.id} · ${STATUS_HELP[i.status]}`}</span>
          </div>
        </div>
        {action ? <span className="bg-brand text-navy rounded-full px-2.5 py-0.5 text-xs font-semibold">{ACTION_LABEL[action] ?? action}</span>
          : <StatusBadge status={i.status} className="hidden sm:inline-flex" />}
        <ArrowRight className="text-muted-foreground size-4 shrink-0 transition-transform group-hover:translate-x-0.5" />
      </Link>
    </li>
  )
}

function Empty({ icon: Icon, title, text, cta }: { icon: React.ElementType; title: string; text?: string; cta?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
      <span className="bg-secondary text-secondary-foreground mb-1 grid size-12 place-items-center rounded-2xl"><Icon className="size-6" /></span>
      <p className="font-medium">{title}</p>
      {text && <p className="text-muted-foreground max-w-xs text-sm">{text}</p>}
      {cta}
    </div>
  )
}

function Head({ title, href, link }: { title: string; href?: string; link?: string }) {
  return (
    <CardHeader className="flex flex-row items-center justify-between">
      <CardTitle>{title}</CardTitle>
      {href && <Button asChild variant="ghost" size="sm" className="-my-2"><Link href={href}>{link} <ArrowRight /></Link></Button>}
    </CardHeader>
  )
}

/** Inline composer: the first words of an idea, carried into the full form. */
function QuickIdea() {
  const router = useRouter()
  const [text, setText] = useState("")
  return (
    <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); router.push(`/submit${text.trim() ? `?text=${encodeURIComponent(text.trim())}` : ""}`) }}>
      <label htmlFor="quick-idea" className="sr-only">Describe your idea</label>
      <input id="quick-idea" value={text} onChange={(e) => setText(e.target.value)} placeholder="I have an idea to…"
        className="h-12 w-full rounded-xl border sm:flex-1 border-white/15 bg-white/10 px-4 text-[15px] text-white placeholder:text-white/60 focus-visible:border-white/40 focus-visible:ring-2 focus-visible:ring-[#FFB08A] focus-visible:outline-none" />
      <Button type="submit" size="lg" className="h-12">Continue <ArrowRight /></Button>
    </form>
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
  const emp = hasRole(user, "EMP")

  useEffect(() => {
    if (!user) return
    if (emp) apiFetch<IdeaSummary[]>("/api/ideas?mine=true").then(setMine).catch(() => setMine([]))
    if (reviewer) apiFetch<IdeaSummary[]>("/api/ideas").then(setIdeas).catch(() => setIdeas([]))
    if (emp && !reviewer) apiFetch<IdeaSummary[]>("/api/ideas").then((r) => setRecent(r.filter((i) => i.submitter_id !== user.id).slice(0, 4))).catch(() => setRecent([]))
    if (emp || reviewer) apiFetch<Meta>("/api/meta").then(setMeta).catch(() => {})
    if (admin) apiFetch<SetupView>("/api/tenant/setup").then(setSetup).catch(() => {})
    if (owner) deliveryApi.initiatives().then((r) => setInits(r.filter((x) => x.owner_id === user.id))).catch(() => setInits([]))
  }, [user, reviewer, admin, owner, emp])

  if (!user) return null
  const first = user.name.split(" ")[0]
  const todo = (ideas ?? []).filter((i) => i.my_action && i.my_action !== "revise")
  const revise = (mine ?? []).filter((i) => i.status === "Needs Revision")
  const inReview = (mine ?? []).filter((i) => REVIEW.includes(i.status)).length
  const approved = (mine ?? []).filter((i) => WON.includes(i.status)).length
  const done = setup?.checks.filter((c) => c.done).length ?? 0
  const total = setup?.checks.length ?? 0
  const pending = setup?.tenant.status === "pending_setup"
  const today = new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })

  // The one question the page answers: what should I do next?
  let headline = "Turn a good thought into measurable impact."
  let next: React.ReactNode = null
  if (reviewer && ideas) {
    headline = todo.length ? `${todo.length} ${todo.length === 1 ? "idea is" : "ideas are"} waiting for you.` : "You're all caught up. Nice work."
    if (todo.length) next = <Button asChild size="lg" className="h-12"><Link href={`/ideas/${todo[0].id}`}>Start with {todo[0].id} <ArrowRight /></Link></Button>
  } else if (revise.length) {
    headline = `${revise[0].id} needs a quick update from you.`
    next = <Button asChild size="lg" className="h-12"><Link href={`/ideas/${revise[0].id}`}>Update it now <ArrowRight /></Link></Button>
  } else if (admin && setup && pending) {
    headline = `Let's finish setting up ${setup.tenant.name}.`
    next = <Button asChild size="lg" className="h-12"><Link href="/settings?tab=setup">Continue setup <ArrowRight /></Link></Button>
  } else if (emp) {
    headline = "What could work better here?"
  } else if (admin) {
    headline = "Your workspace at a glance."
  }

  const chips: { label: string; value: number | string; href: string }[] = []
  if (reviewer) chips.push({ label: "Need your action", value: ideas ? todo.length : "–", href: "/manager" })
  if (emp && (!reviewer || (mine?.length ?? 0) > 0)) chips.push(
    { label: "My ideas in review", value: mine ? inReview : "–", href: "/employee?group=review" },
    { label: "Need my update", value: mine ? revise.length : "–", href: "/employee?group=revise" },
    { label: "Approved", value: mine ? approved : "–", href: "/employee?group=approved" },
  )
  if (owner) chips.push({ label: "My initiatives", value: inits ? inits.length : "–", href: "/delivery" })
  if (admin && setup && pending) chips.push({ label: "Setup steps done", value: `${done}/${total}`, href: "/settings?tab=setup" })

  return (
    <div className="space-y-6">
      {/* Hero: date, one headline, the next step, and the numbers that matter */}
      <section className="hero-navy relative overflow-hidden rounded-3xl p-6 text-white sm:p-8" aria-labelledby="hello">
        <div className="dot-grid pointer-events-none absolute inset-0 opacity-60" aria-hidden />
        <div className="relative space-y-6">
          <div className="space-y-2">
            <p className="text-sm text-white/70">{today}</p>
            <h1 id="hello" className="text-[28px] leading-tight font-semibold sm:text-4xl">{greeting()}, {first}.</h1>
            <p className="max-w-2xl text-lg text-white/85">{headline}</p>
          </div>
          {next ?? (emp && !reviewer ? <div className="max-w-2xl"><QuickIdea /></div> : null)}
          {chips.length > 0 && (
            <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
              {chips.map((c) => (
                <Link key={c.label} href={c.href} className="group flex items-center gap-3 rounded-2xl border border-white/10 bg-white/[0.07] px-4 py-2.5 transition-colors hover:bg-white/[0.12] focus-visible:ring-2 focus-visible:ring-[#FFB08A] focus-visible:outline-none">
                  <span className="text-2xl font-semibold tabular-nums">{c.value}</span>
                  <span className="text-sm leading-tight text-white/75">{c.label}</span>
                  <ArrowUpRight className="ml-auto hidden size-4 text-white/50 group-hover:text-white sm:block" />
                </Link>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Bento: the work first, inspiration second */}
      <div className="grid gap-6 lg:grid-cols-3">
        {reviewer && (
          <Card className="gap-2 lg:col-span-2">
            <Head title="Needs your action" href="/manager" link="Review queue" />
            <CardContent className="px-2 sm:px-3">
              {!ideas ? <Skeleton className="mx-3 h-24" /> : todo.length ? <ul>{todo.slice(0, 6).map((i) => <Row key={i.id} i={i} action={i.my_action} />)}</ul>
                : <Empty icon={PartyPopper} title="Inbox zero" text="Nothing is waiting for you. New ideas appear here the moment they need you." />}
            </CardContent>
          </Card>
        )}
        {emp && (
          <Card className={cn("gap-2", !reviewer && "lg:col-span-2")}>
            <Head title="My ideas" href="/employee" link="See all" />
            <CardContent className="px-2 sm:px-3">
              {!mine ? <Skeleton className="mx-3 h-24" /> : mine.length
                ? <ul>{[...revise, ...mine.filter((i) => i.status !== "Needs Revision")].slice(0, 5).map((i) =>
                    <Row key={i.id} i={i} phases action={i.status === "Needs Revision" ? "revise" : null} />)}</ul>
                : <Empty icon={Lightbulb} title="Your first idea starts here" text="Describe a problem or an opportunity in a few lines. AI scores it in seconds." />}
            </CardContent>
          </Card>
        )}
        {meta && meta.strategic_priorities.length > 0 && (emp || reviewer) && (
          <Card className="gap-3">
            <Head title="Company focus" href={admin ? undefined : "/company"} link="About" />
            <CardContent className="space-y-3">
              <p className="text-muted-foreground flex items-start gap-2 text-sm"><Sparkles className="text-brand mt-0.5 size-4 shrink-0" aria-hidden />Ideas that move these forward score higher on strategic fit.</p>
              <ul className="space-y-1.5">{meta.strategic_priorities.slice(0, 6).map((p, n) => (
                <li key={p.id} title={p.detail ?? undefined} className="flex items-center gap-3 text-sm">
                  <span className="bg-muted text-navy grid size-6 shrink-0 place-items-center rounded-md text-[11px] font-semibold tabular-nums">{n + 1}</span>
                  <span className="truncate">{p.label}</span>
                </li>))}</ul>
            </CardContent>
          </Card>
        )}
        {recent && recent.length > 0 && (
          <Card className="gap-2 lg:col-span-2">
            <Head title="New from colleagues" href="/ideas" link="Explore" />
            <CardContent className="px-2 sm:px-3"><ul>{recent.map((i) => <Row key={i.id} i={i} by />)}</ul></CardContent>
          </Card>
        )}
        {owner && (
          <Card className="gap-2">
            <Head title="My initiatives" href="/delivery" link="Portfolio" />
            <CardContent className="px-2 sm:px-3">
              {!inits ? <Skeleton className="mx-3 h-24" /> : inits.length ? (
                <ul>{inits.slice(0, 5).map((x) => (
                  <li key={x.id}><Link href={`/delivery/${x.id}`} className="hover:bg-muted/70 flex items-center gap-3 rounded-xl px-3 py-3">
                    <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{x.title}</div>
                      <div className="mt-1.5 flex items-center gap-2"><Progress value={x.milestones_summary.progress_pct} className="h-1.5 flex-1" />
                        <span className="text-muted-foreground text-xs tabular-nums">{x.milestones_summary.done}/{x.milestones_summary.total}</span></div></div>
                    <ArrowRight className="text-muted-foreground size-4" /></Link></li>))}</ul>
              ) : <Empty icon={ClipboardList} title="No initiatives yet" text="Approved ideas you own will show here." />}
            </CardContent>
          </Card>
        )}
        {admin && setup && (
          <Card className="gap-3 lg:col-span-2">
            <Head title="Workspace setup" href="/settings" link="Open setup" />
            <CardContent className="space-y-4">
              <div className="flex items-center gap-3"><Progress value={total ? (done / total) * 100 : 0} className="h-2 flex-1" /><span className="text-muted-foreground text-sm tabular-nums">{done} of {total}</span></div>
              <ul className="grid gap-2 sm:grid-cols-2">{setup.checks.map((c) => (
                <li key={c.key} className={cn("flex items-center gap-2.5 rounded-xl border px-3 py-2.5 text-sm", c.done ? "bg-muted/40" : "bg-card")}>
                  {c.done ? <CheckCircle2 className="text-success size-[18px] shrink-0" /> : <CircleDashed className="text-muted-foreground size-[18px] shrink-0" />}
                  <span className={c.done ? "text-muted-foreground" : "font-medium"}>{c.label}</span>
                </li>))}</ul>
            </CardContent>
          </Card>
        )}
        {admin && !emp && !reviewer && (
          <Card className="gap-3">
            <Head title="Quick links" />
            <CardContent className="grid gap-2">
              {[["People & roles", "/settings?tab=people", Target], ["Approval policy", "/settings?tab=policy", Rocket], ["AI model", "/settings?tab=ai", Sparkles]].map(([l, h, I]) => {
                const Icon = I as React.ElementType
                return <Link key={l as string} href={h as string} className="hover:bg-muted/70 flex items-center gap-3 rounded-xl border px-3 py-2.5 text-sm font-medium"><Icon className="text-brand size-4" />{l as string}<ArrowRight className="text-muted-foreground ml-auto size-4" /></Link>
              })}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  )
}
