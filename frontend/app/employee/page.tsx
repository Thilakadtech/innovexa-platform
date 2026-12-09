"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { CheckCircle2, Flag, Plus, Scale, XCircle } from "lucide-react"

import { IdeaTable } from "@/components/idea-table"
import { PageHeader } from "@/components/page-header"
import { StatTile } from "@/components/stat-tile"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { apiFetch } from "@/lib/api"
import type { IdeaSummary } from "@/lib/types"

const GROUPS: { key: string; label: string; s: string[]; icon: React.ElementType; tone: "default" | "warning" | "teal" }[] = [
  { key: "review", label: "In review", s: ["Submitted", "Under Review", "Decision Pending"], icon: Scale, tone: "default" },
  { key: "revise", label: "Need your update", s: ["Needs Revision"], icon: Flag, tone: "warning" },
  { key: "approved", label: "Approved", s: ["Approved", "In Implementation", "Implemented", "Impact Verified", "Closed"], icon: CheckCircle2, tone: "teal" },
  { key: "closed", label: "Not progressed", s: ["Rejected", "Parked", "Withdrawn"], icon: XCircle, tone: "default" },
]

export default function MyIdeas() {
  const [ideas, setIdeas] = useState<IdeaSummary[] | null>(null)
  const [error, setError] = useState("")
  const [tab, setTab] = useState("all")
  useEffect(() => {
    apiFetch<IdeaSummary[]>("/api/ideas?mine=true").then(setIdeas).catch((e) => setError(e.message))
  }, [])
  const count = (s: string[]) => ideas?.filter((i) => s.includes(i.status)).length ?? 0
  const g = GROUPS.find((x) => x.key === tab)
  const shown = (ideas ?? []).filter((i) => !g || g.s.includes(i.status))

  return (
    <div className="space-y-6">
      <PageHeader title="My ideas" actions={<Button asChild><Link href="/submit"><Plus /> Submit an idea</Link></Button>} />
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {GROUPS.map((x) => <StatTile key={x.key} icon={x.icon} tone={x.tone} label={x.label} value={ideas ? count(x.s) : "–"} />)}
      </div>
      <Tabs value={tab} onValueChange={setTab}>
        <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
          <TabsList>
            <TabsTrigger value="all">All</TabsTrigger>
            {GROUPS.map((x) => <TabsTrigger key={x.key} value={x.key}>{x.label}</TabsTrigger>)}
          </TabsList>
        </div>
      </Tabs>
      <Card className="py-0">
        {ideas ? <IdeaTable ideas={shown} showScore={false} empty={ideas.length ? "Nothing in this group." : "You haven't submitted an idea yet."} /> : <Skeleton className="m-4 h-32" />}
      </Card>
    </div>
  )
}
