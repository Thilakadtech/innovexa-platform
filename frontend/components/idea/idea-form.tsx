"use client"

import { useEffect, useState } from "react"
import { Check, ChevronDown, ChevronRight, Lock } from "lucide-react"

import SimilarIdeasPanel from "@/components/overlap/SimilarIdeasPanel"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { apiFetch } from "@/lib/api"
import type { IdeaDetails, IdeaType, IdeaTypeInfo, Meta } from "@/lib/types"

export interface IdeaFields {
  title: string
  department: string
  description: string
  expected_impact: string
  details: IdeaDetails
  visibility: "normal" | "sensitive"
  idea_type: IdeaType | ""
}

export const EMPTY_IDEA: IdeaFields = {
  title: "", department: "", description: "", expected_impact: "", details: {}, visibility: "normal", idea_type: "",
}

const EXTRA: { key: keyof IdeaDetails; label: string; placeholder: string }[] = [
  { key: "problem", label: "Problem", placeholder: "What goes wrong today, and for whom?" },
  { key: "solution", label: "Proposed solution", placeholder: "How would it work?" },
  { key: "affected_people", label: "Who is affected", placeholder: "Teams, roles or clients affected" },
  { key: "evidence", label: "Evidence", placeholder: "Data or examples you already have" },
]
const GROWTH_EXTRA: { key: keyof IdeaDetails; label: string; placeholder: string }[] = [
  { key: "target_customer", label: "Who is it for", placeholder: "Which clients, users or market? Has anyone asked for it?" },
  { key: "market_opportunity", label: "Why there is demand", placeholder: "Client requests, gaps, competitors or alternatives today" },
  { key: "revenue_model", label: "How it earns or protects revenue", placeholder: "Pricing, subscription, change request, renewal..." },
]

/** Submission form: one description box is enough. Title, department and the extra detail are optional. */
export function IdeaForm({ value, onChange, showSimilar = true, excludeId }: {
  value: IdeaFields; onChange: (v: IdeaFields) => void; showSimilar?: boolean; excludeId?: string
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
  const growth = types.find((t) => t.key === value.idea_type)?.growth ?? false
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
      <label className="flex items-start gap-2 text-sm">
        <Checkbox checked={value.visibility === "sensitive"} className="mt-0.5"
          onCheckedChange={(c) => onChange({ ...value, visibility: c ? "sensitive" : "normal" })} />
        <span><span className="flex items-center gap-1 font-medium"><Lock className="size-3.5" /> Sensitive idea</span>
          <span className="text-muted-foreground">Only you and the people reviewing it can see it.</span></span>
      </label>
      {showSimilar && <SimilarIdeasPanel title={value.title} department={value.department} description={value.description}
        expected_impact={value.expected_impact} excludeId={excludeId} />}
    </div>
  )
}

export function ideaValid(v: IdeaFields) {
  return v.description.trim().length >= 10
}

export function ideaPayload(v: IdeaFields) {
  const details = Object.fromEntries(Object.entries(v.details).filter(([, x]) => x && String(x).trim()))
  return {
    title: v.title.trim() || null,
    department: v.department || null,
    description: v.description.trim(),
    expected_impact: v.expected_impact.trim(),
    details: Object.keys(details).length ? details : null,
    visibility: v.visibility,
    idea_type: v.idea_type || null,
  }
}
