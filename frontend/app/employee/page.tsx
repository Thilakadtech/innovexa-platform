"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { PlusCircle } from "lucide-react"

import { IdeaTable } from "@/components/idea-table"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { apiFetch } from "@/lib/api"
import type { IdeaSummary } from "@/lib/types"

const GROUPS: [string, string[]][] = [
  ["In review", ["Submitted", "Under Review", "Decision Pending"]],
  ["Needs your revision", ["Needs Revision"]],
  ["Approved & in delivery", ["Approved", "In Implementation", "Implemented", "Impact Verified", "Closed"]],
  ["Not progressed", ["Rejected", "Parked", "Withdrawn"]],
]

export default function EmployeeHome() {
  const [ideas, setIdeas] = useState<IdeaSummary[] | null>(null)
  const [error, setError] = useState("")
  useEffect(() => {
    apiFetch<IdeaSummary[]>("/api/ideas?mine=true").then(setIdeas).catch((e) => setError(e.message))
  }, [])
  const needs = ideas?.filter((i) => i.status === "Needs Revision") ?? []
  const count = (s: string[]) => ideas?.filter((i) => s.includes(i.status)).length ?? 0

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">My ideas</h1>
          <p className="text-muted-foreground text-sm">Track your submissions, reviews, decisions and delivery.</p>
        </div>
        <Button asChild><Link href="/submit"><PlusCircle /> Submit an idea</Link></Button>
      </div>
      {error && <Alert variant="destructive"><AlertTitle>Could not load ideas</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}
      {needs.length > 0 && (
        <Alert className="border-amber-200 bg-amber-50">
          <AlertTitle>{needs.length} idea{needs.length > 1 ? "s" : ""} need{needs.length > 1 ? "" : "s"} your revision</AlertTitle>
          <AlertDescription>
            {needs.map((n) => <Link key={n.id} className="underline" href={`/ideas/${n.id}`}>{n.id} {n.title}</Link>)}
          </AlertDescription>
        </Alert>
      )}
      <div className="grid gap-4 sm:grid-cols-4">
        {GROUPS.map(([label, s]) => (
          <Card key={label} className="gap-1 py-4">
            <CardHeader className="px-4"><CardDescription>{label}</CardDescription></CardHeader>
            <CardContent className="px-4 text-2xl font-semibold">{count(s)}</CardContent>
          </Card>
        ))}
      </div>
      <Card>
        <CardHeader><CardTitle>Submissions</CardTitle></CardHeader>
        <CardContent>{ideas ? <IdeaTable ideas={ideas} showScore={false} /> : <p className="text-muted-foreground text-sm">Loading…</p>}</CardContent>
      </Card>
    </div>
  )
}
