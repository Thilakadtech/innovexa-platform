"use client"

import { useEffect, useState } from "react"
import { Building, Target, Users } from "lucide-react"

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { apiFetch } from "@/lib/api"
import { cn } from "@/lib/utils"

type Mode = "company" | "department"
const OPTIONS: { mode: Mode; icon: React.ElementType; title: string; hint: string }[] = [
  { mode: "company", icon: Building, title: "Whole company", hint: "Best for small companies and startups: everyone sees every problem and can propose ideas." },
  { mode: "department", icon: Users, title: "Each department", hint: "Best for large companies: people see their own department's problems, ones they filed or support, and leadership sees all." },
]

/** Admin setting: who can see filed problem statements. */
export function ProblemVisibilityCard() {
  const [mode, setMode] = useState<Mode | null>(null)
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")
  useEffect(() => { apiFetch<{ visibility: Mode }>("/api/problems/settings").then((r) => setMode(r.visibility)).catch((e) => setError(e.message)) }, [])
  const save = async (m: Mode) => {
    setError(""); setMsg("")
    try {
      const r = await apiFetch<{ visibility: Mode }>("/api/problems/settings", { method: "PUT", body: JSON.stringify({ visibility: m }) })
      setMode(r.visibility); setMsg("Saved.")
    } catch (e) { setError((e as Error).message) }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Target className="text-brand size-5" /> Who sees problem statements</CardTitle>
        <CardDescription>Every idea starts from a problem statement. Choose how widely filed problems are shared.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label="Problem visibility">
          {OPTIONS.map((o) => (
            <button key={o.mode} type="button" role="radio" aria-checked={mode === o.mode} onClick={() => save(o.mode)} disabled={mode === null}
              className={cn("flex gap-3 rounded-xl border p-3 text-left text-sm transition-colors", mode === o.mode ? "border-navy ring-navy ring-1" : "hover:bg-muted/40")}>
              <span className={cn("grid size-9 shrink-0 place-items-center rounded-lg", mode === o.mode ? "bg-navy text-white" : "bg-muted text-navy")}><o.icon className="size-4" /></span>
              <span><span className="block font-medium">{o.title}</span><span className="text-muted-foreground block text-xs">{o.hint}</span></span>
            </button>
          ))}
        </div>
        {msg && <p className="text-sm text-emerald-700" role="status">{msg}</p>}
        {error && <p className="text-destructive text-sm">{error}</p>}
      </CardContent>
    </Card>
  )
}
