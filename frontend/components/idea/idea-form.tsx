"use client"

import { useEffect, useState } from "react"
import { Check, ChevronDown, ChevronRight, Lock, ShieldAlert, UserPlus, X } from "lucide-react"

import SimilarIdeasPanel from "@/components/overlap/SimilarIdeasPanel"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import type { ProgrammeConfig } from "@/lib/innovation"

export type ProgrammeLite = { name: string; config: Pick<ProgrammeConfig, "categories" | "rules" | "multiple_categories"> }
import type { IdeaDetails, IdeaType, IdeaTypeInfo, Meta, User } from "@/lib/types"

export interface IdeaFields {
  title: string
  department: string
  description: string
  expected_impact: string
  details: IdeaDetails
  visibility: "normal" | "sensitive"
  idea_type: IdeaType | ""
  /** Innovation-to-Impact: where the innovation is today (1-6), programme categories and the named team */
  maturity_stage: number | null
  categories: string[]
  contributor_ids: string[]
  confidentiality_ack: boolean
  touches_customer_systems: boolean
}

export const EMPTY_IDEA: IdeaFields = {
  title: "", department: "", description: "", expected_impact: "", details: {}, visibility: "normal", idea_type: "",
  maturity_stage: null, categories: [], contributor_ids: [], confidentiality_ack: false, touches_customer_systems: false,
}

type F = { key: keyof IdeaDetails; label: string; placeholder: string; from: number; link?: boolean }
/** Extra questions that appear as the maturity stage rises: proportionate, never all mandatory. */
const STAGE_FIELDS: F[] = [
  { key: "technical_approach", label: "Design or technical approach", placeholder: "Workflow, architecture or mock-up in a few lines", from: 3 },
  { key: "completed_work", label: "What you have already done", placeholder: "Design, scripts, experiments, conversations…", from: 3 },
  { key: "remaining_work", label: "What remains to be done", placeholder: "What is still needed to use it more widely", from: 3 },
  { key: "technologies", label: "Technologies or tools used", placeholder: "e.g. Python, Power Automate, Jira API", from: 3 },
  { key: "poc_description", label: "The POC or solution", placeholder: "What you built and how it works", from: 4 },
  { key: "what_works", label: "What works today", placeholder: "What it can already do", from: 4 },
  { key: "demo_link", label: "Demo link", placeholder: "https://… (an approved internal link)", from: 4, link: true },
  { key: "repo_link", label: "Repository link", placeholder: "https://… (company repository)", from: 4, link: true },
  { key: "tested", label: "What has been tested", placeholder: "Who tried it, on what, for how long", from: 4 },
  { key: "test_results", label: "Test results", placeholder: "What happened when it was tested", from: 4 },
  { key: "limitations", label: "Known limitations", placeholder: "What it does not handle yet", from: 4 },
  { key: "effort_invested", label: "Time and effort invested", placeholder: "e.g. about 20 hours over 3 weeks (optional)", from: 4 },
  { key: "results", label: "Results or observations", placeholder: "What you observed in the pilot", from: 5 },
  { key: "deployment_status", label: "Deployment status", placeholder: "Where it runs and who maintains it", from: 6 },
  { key: "adoption", label: "Existing users or adoption", placeholder: "Who uses it today and how often", from: 6 },
  { key: "measured_results", label: "Measured results", placeholder: "Numbers you measured, and how (owner-reported until verified)", from: 6 },
]

const EXTRA: { key: keyof IdeaDetails; label: string; placeholder: string }[] = [
  { key: "problem", label: "Problem", placeholder: "What goes wrong today, and for whom?" },
  { key: "solution", label: "Proposed solution", placeholder: "How would it work?" },
  { key: "affected_people", label: "Who is affected", placeholder: "Teams, roles or clients affected" },
  { key: "evidence", label: "Evidence", placeholder: "Data or examples you already have" },
  { key: "risks_dependencies", label: "Risks and dependencies", placeholder: "What could go wrong, what it depends on" },
  { key: "security_notes", label: "Security and customer-data considerations", placeholder: "Access it needs, data it touches (describe, never paste data)" },
]
const GROWTH_EXTRA: { key: keyof IdeaDetails; label: string; placeholder: string }[] = [
  { key: "target_customer", label: "Who is it for", placeholder: "Which clients, users or market? Has anyone asked for it?" },
  { key: "market_opportunity", label: "Why there is demand", placeholder: "Client requests, gaps, competitors or alternatives today" },
  { key: "revenue_model", label: "How it earns or protects revenue", placeholder: "Pricing, subscription, change request, renewal..." },
]

/** Submission form: one description box is enough. Title, department and the extra detail are optional. */
export function IdeaForm({ value, onChange, showSimilar = true, excludeId, programme, team = true }: {
  value: IdeaFields; onChange: (v: IdeaFields) => void; showSimilar?: boolean; excludeId?: string
  /** the innovation programme this submission goes into (categories, confidentiality and customer rules) */
  programme?: ProgrammeLite | null
  /** show the team picker (new submissions; the idea page manages the team itself) */
  team?: boolean
}) {
  const [departments, setDepartments] = useState<string[]>([])
  const [types, setTypes] = useState<IdeaTypeInfo[]>([])
  const [more, setMore] = useState(Object.values(value.details).some(Boolean))
  useEffect(() => {
    apiFetch<Meta>("/api/meta").then((m) => {
      setDepartments(m.departments)
      setTypes(m.idea_types ?? [])
    }).catch(() => {})
  }, [])
  const [people, setPeople] = useState<User[]>([])
  useEffect(() => { if (team) apiFetch<User[]>("/api/users").then(setPeople).catch(() => {}) }, [team])
  const growth = types.find((t) => t.key === value.idea_type)?.growth ?? false
  const stage = value.maturity_stage ?? 0
  const stageFields = STAGE_FIELDS.filter((f) => stage >= f.from)
  const rules = programme?.config.rules
  const toggleCat = (k: string) => {
    const on = value.categories.includes(k)
    const multi = programme?.config.multiple_categories ?? true
    onChange({ ...value, categories: on ? value.categories.filter((c) => c !== k) : multi ? [...value.categories, k] : [k] })
  }
  const set = (k: "title" | "department" | "description" | "expected_impact") => (v: string) => onChange({ ...value, [k]: v })
  const setDetail = (k: keyof IdeaDetails) => (v: string) => onChange({ ...value, details: { ...value.details, [k]: v } })

  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Label htmlFor="description">Describe your idea <span className="text-destructive">*</span></Label>
        <Textarea id="description" rows={6} className="min-h-40 text-base leading-relaxed" value={value.description} onChange={(e) => set("description")(e.target.value)}
          placeholder={growth ? "In your own words: what would we offer or change, and for which clients or users?" : "In your own words: what is the idea and how could it help the company?"} />
        <p className="text-muted-foreground text-xs">{value.description.trim().length < 10 ? "A sentence or two is enough to start." : "Good. Add the problem it solves and who benefits for a stronger score."}</p>
      </div>
      {programme && programme.config.categories.length > 0 && (
        <div className="space-y-2">
          <Label>{programme.name} category <span className="text-muted-foreground text-xs font-normal">({programme.config.multiple_categories === false ? "pick one" : "pick any that fit"})</span></Label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {programme.config.categories.map((c) => {
              const on = value.categories.includes(c.key)
              return (
                <button key={c.key} type="button" aria-pressed={on} onClick={() => toggleCat(c.key)}
                  className={`relative cursor-pointer rounded-xl border p-3 text-left text-sm transition-colors ${on ? "border-navy bg-card ring-navy ring-1" : "bg-card hover:bg-muted/40"}`}>
                  {on && <Check className="bg-navy absolute top-2.5 right-2.5 size-4 rounded-full p-0.5 text-white" aria-hidden />}
                  <span className="block pr-5 font-medium">{c.label}</span>
                  {c.description && <span className="text-muted-foreground block text-xs">{c.description}</span>}
                </button>
              )
            })}
          </div>
          <p className="text-muted-foreground text-xs">Small counts: turning a two-hour manual task into ten minutes is real innovation.</p>
        </div>
      )}
      {stageFields.length > 0 && (
        <div className="space-y-3 rounded-xl border border-dashed p-4">
          <div>
            <p className="text-sm font-semibold">Your work so far</p>
            <p className="text-muted-foreground text-xs">{programme
              ? "Optional. Tell the panel what already exists so your effort is recognised. A POC shows a working concept; the panel checks the evidence."
              : "Optional. Tell reviewers what already exists so your effort is recognised. A POC shows a working concept; reviewers check the evidence."}</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {stageFields.map((f) => (
              <div key={f.key} className="space-y-2">
                <Label htmlFor={f.key}>{f.label}</Label>
                {f.link ? (
                  <Input id={f.key} type="url" inputMode="url" value={value.details[f.key] ?? ""} onChange={(e) => setDetail(f.key)(e.target.value)} placeholder={f.placeholder} />
                ) : (
                  <Textarea id={f.key} rows={2} value={value.details[f.key] ?? ""} onChange={(e) => setDetail(f.key)(e.target.value)} placeholder={f.placeholder} />
                )}
              </div>
            ))}
          </div>
        </div>
      )}
      <div className="space-y-2">
        <Label>Type <span className="text-muted-foreground text-xs font-normal">(optional)</span></Label>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {types.map((t) => {
            const on = value.idea_type === t.key
            return (
              <button key={t.key} type="button" aria-pressed={on}
                onClick={() => onChange({ ...value, idea_type: on ? "" : t.key })}
                className={`relative cursor-pointer rounded-xl border p-3 text-left text-sm transition-colors ${on ? "border-navy bg-card ring-navy ring-1" : "bg-card hover:border-input hover:bg-muted/40"}`}>
                {on && <Check className="bg-navy absolute top-2.5 right-2.5 size-4 rounded-full p-0.5 text-white" aria-hidden />}
                <span className="block pr-5 font-medium">{t.label}</span>
                <span className="text-muted-foreground hidden text-xs sm:block">{t.hint}</span>
              </button>
            )
          })}
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-[1fr_220px]">
        <div className="space-y-2">
          <Label htmlFor="title">Title <span className="text-muted-foreground text-xs font-normal">(optional)</span></Label>
          <Input id="title" value={value.title} onChange={(e) => set("title")(e.target.value)} placeholder="We can suggest one" maxLength={150} />
        </div>
        <div className="space-y-2">
          <Label>Department <span className="text-muted-foreground text-xs font-normal">(optional)</span></Label>
          <Select value={value.department} onValueChange={set("department")}>
            <SelectTrigger className="w-full"><SelectValue placeholder="Your own department" /></SelectTrigger>
            <SelectContent>{departments.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
          </Select>
        </div>
      </div>
      <div className="space-y-2">
        <Label htmlFor="impact">Expected impact <span className="text-muted-foreground text-xs font-normal">(optional)</span></Label>
        <Textarea id="impact" rows={2} value={value.expected_impact} onChange={(e) => set("expected_impact")(e.target.value)}
          placeholder={growth ? "Revenue, client value or retention you expect" : "Time, cost or quality you expect to gain"} />
      </div>
      {growth && (
        <div className="grid gap-4 rounded-lg border border-dashed p-4 sm:grid-cols-3">
          <p className="text-muted-foreground text-xs sm:col-span-3">Business case (optional)</p>
          {GROWTH_EXTRA.map((f) => (
            <div key={f.key} className="space-y-2">
              <Label htmlFor={f.key}>{f.label}</Label>
              <Textarea id={f.key} rows={2} value={value.details[f.key] ?? ""} onChange={(e) => setDetail(f.key)(e.target.value)} placeholder={f.placeholder} />
            </div>
          ))}
        </div>
      )}
      <button type="button" className="text-navy flex cursor-pointer items-center gap-1 text-sm font-medium hover:underline" onClick={() => setMore(!more)}>
        {more ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />} More detail (optional)
      </button>
      {more && (
        <div className="grid gap-4 rounded-lg border p-4 sm:grid-cols-2">
          {EXTRA.map((f) => (
            <div key={f.key} className="space-y-2">
              <Label htmlFor={f.key}>{f.label}</Label>
              <Textarea id={f.key} rows={2} value={value.details[f.key] ?? ""} onChange={(e) => setDetail(f.key)(e.target.value)} placeholder={f.placeholder} />
            </div>
          ))}
        </div>
      )}
      {team && (
        <div className="space-y-2">
          <Label>Team <span className="text-muted-foreground text-xs font-normal">(optional: named colleagues who worked on it)</span></Label>
          <div className="flex flex-wrap items-center gap-2">
            {value.contributor_ids.map((id) => {
              const p = people.find((x) => x.id === id)
              return (
                <span key={id} className="bg-muted inline-flex items-center gap-1 rounded-full py-1 pr-1 pl-3 text-sm">
                  {p?.name ?? id}
                  <button type="button" aria-label={`Remove ${p?.name ?? id}`} className="hover:bg-background rounded-full p-0.5"
                    onClick={() => onChange({ ...value, contributor_ids: value.contributor_ids.filter((x) => x !== id) })}><X className="size-3.5" /></button>
                </span>
              )
            })}
            <Select value="" onValueChange={(id) => id && !value.contributor_ids.includes(id) && onChange({ ...value, contributor_ids: [...value.contributor_ids, id] })}>
              <SelectTrigger className="h-8 w-auto gap-1 text-sm"><UserPlus className="size-4" /><SelectValue placeholder="Add a colleague" /></SelectTrigger>
              <SelectContent>{people.filter((p) => !value.contributor_ids.includes(p.id) && (p.roles ?? []).some((r) => r !== "ADM" && r !== "PLT")).map((p) => (
                <SelectItem key={p.id} value={p.id}>{p.name} <span className="text-muted-foreground">· {p.department}</span></SelectItem>
              ))}</SelectContent>
            </Select>
          </div>
          {programme?.config.rules.team_split_equal && value.contributor_ids.length > 0 && (
            <p className="text-muted-foreground text-xs">Team entries split rewards equally among named members.</p>
          )}
        </div>
      )}
      <Alert className="border-amber-200 bg-[#FFF8E6]">
        <ShieldAlert className="size-4 text-amber-700" />
        <AlertTitle>Share the idea, never the data</AlertTitle>
        <AlertDescription className="space-y-2">
          <p>Don&apos;t put customer data, patient information, credentials or screenshots of production systems in the text or attachments. Describe the problem instead.</p>
          {rules?.customer_approval_required && (
            <label className="text-foreground flex items-start gap-2">
              <Checkbox checked={value.touches_customer_systems} className="mt-0.5" onCheckedChange={(c) => onChange({ ...value, touches_customer_systems: !!c })} />
              <span>It touches {rules.customer_names.length ? rules.customer_names.join(", ") + " or other" : "a"} customer systems <span className="text-muted-foreground">(the customer is consulted before any POC starts)</span></span>
            </label>
          )}
          {rules?.confidentiality_ack_required && (
            <label className="text-foreground flex items-start gap-2 font-medium">
              <Checkbox checked={value.confidentiality_ack} className="mt-0.5" onCheckedChange={(c) => onChange({ ...value, confidentiality_ack: !!c })} />
              <span>I confirm this submission contains no customer data, patient information, credentials or production screenshots. <span className="text-destructive">*</span></span>
            </label>
          )}
        </AlertDescription>
      </Alert>
      <label className="flex items-start gap-2 text-sm">
        <Checkbox checked={value.visibility === "sensitive"} className="mt-0.5"
          onCheckedChange={(c) => onChange({ ...value, visibility: c ? "sensitive" : "normal" })} />
        <span><span className="flex items-center gap-1 font-medium"><Lock className="size-3.5" /> Sensitive idea</span>
          <span className="text-muted-foreground">Only you and the people reviewing it can see it.</span></span>
      </label>
      {showSimilar && <SimilarIdeasPanel title={value.title} department={value.department} description={value.description}
        expected_impact={value.expected_impact} excludeId={excludeId}
        details={{ problem: value.details.problem, solution: value.details.solution,
          affected_people: value.details.affected_people, target_customer: value.details.target_customer }} />}
    </div>
  )
}

export function ideaValid(v: IdeaFields, programme?: ProgrammeLite | null) {
  return v.description.trim().length >= 10 && (!programme?.config.rules.confidentiality_ack_required || v.confidentiality_ack)
}

export function ideaPayload(v: IdeaFields, opts: { team?: boolean } = { team: true }) {
  const details = Object.fromEntries(Object.entries(v.details).filter(([, x]) => x && String(x).trim()))
  return {
    title: v.title.trim() || null,
    department: v.department || null,
    description: v.description.trim(),
    expected_impact: v.expected_impact.trim(),
    details: Object.keys(details).length ? details : null,
    visibility: v.visibility,
    idea_type: v.idea_type || null,
    maturity_stage: v.maturity_stage,
    categories: v.categories,
    confidentiality_ack: v.confidentiality_ack,
    touches_customer_systems: v.touches_customer_systems,
    ...(opts.team ? { contributor_ids: v.contributor_ids } : {}),
  }
}
