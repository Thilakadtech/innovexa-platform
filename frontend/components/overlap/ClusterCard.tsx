"use client";
import Link from "next/link";
import { Link2, Merge, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { pct, type Cluster } from "@/lib/overlap";
import { LevelBadge } from "./LevelBadge";

const SUGGESTED: Record<string, string> = { merge: "merge them", "review: merge or link": "merge or link them", "already linked": "already linked, nothing to do" };

export function ClusterCard({ c, n, onExplain, onMerge, onLink }: {
  c: Cluster; n: number;
  onExplain: () => void; onMerge: () => void; onLink: () => void;
}) {
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex flex-wrap items-center gap-2 text-base">
          Group {n} <LevelBadge level={c.pairs[0]?.level ?? "related"} />
        </CardTitle>
        <CardDescription>{c.idea_ids.length} similar ideas · suggestion: {SUGGESTED[c.suggested_action] ?? c.suggested_action}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 md:grid-cols-3">
          {c.idea_ids.map(id => (
            <Link key={id} href={`/ideas/${id}`} className="rounded-md border bg-muted/30 p-3 hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
              <p className="text-xs text-muted-foreground">{id} · {c.details?.[id]?.department}</p>
              <p className="font-medium">{c.titles[id]}</p>
              <p className="mt-1 text-xs text-muted-foreground line-clamp-3">{c.details?.[id]?.description}</p>
            </Link>
          ))}
        </div>
        <ul className="space-y-1.5">
          {c.pairs.map(p => (
            <li key={p.a + p.b} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span className="font-mono text-xs">{p.a} ↔ {p.b}</span>
              <Progress value={p.similarity * 100} className="h-1.5 w-24" aria-label={`${pct(p.similarity)} similar`} />
              <span className="text-muted-foreground tabular-nums">{pct(p.similarity)}</span>
              {p.already_linked && <span className="text-xs text-muted-foreground">already linked</span>}
            </li>
          ))}
        </ul>
        {c.shared_aspects.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {c.shared_aspects.map(a => <Badge key={a} variant="secondary">{a}</Badge>)}
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={onExplain}><Sparkles /> Compare</Button>
          <Button variant="outline" onClick={onMerge}><Merge /> Merge…</Button>
          <Button variant="ghost" onClick={onLink}><Link2 /> Link as related</Button>
        </div>
      </CardContent>
    </Card>
  );
}
