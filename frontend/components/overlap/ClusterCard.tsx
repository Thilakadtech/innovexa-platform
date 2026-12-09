"use client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { pct, type Cluster } from "@/lib/overlap";
import { LevelBadge } from "./LevelBadge";

export function ClusterCard({ c, n, onExplain, onMerge, onLink }: {
  c: Cluster; n: number;
  onExplain: () => void; onMerge: () => void; onLink: () => void;
}) {
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          Cluster {n} <LevelBadge level={c.pairs[0]?.level ?? "related"} />
        </CardTitle>
        <CardDescription>{c.idea_ids.length} ideas · suggested: {c.suggested_action}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 md:grid-cols-3">
          {c.idea_ids.map(id => (
            <div key={id} className="rounded-md border bg-muted/30 p-3">
              <p className="text-xs text-muted-foreground">{id} · {c.details?.[id]?.department}</p>
              <p className="font-medium">{c.titles[id]}</p>
              <p className="mt-1 text-xs text-muted-foreground line-clamp-4">{c.details?.[id]?.description}</p>
            </div>
          ))}
        </div>
        <div className="space-y-1">
          {c.pairs.map(p => (
            <div key={p.a + p.b} className="flex items-center gap-3 text-sm">
              <span className="w-40">{p.a} ↔ {p.b}</span>
              <Progress value={p.similarity * 100} className="h-1.5 w-32" />
              <span className="w-10 text-muted-foreground">{pct(p.similarity)}</span>
              <LevelBadge level={p.level} />
              {p.already_linked && <span className="text-xs text-muted-foreground">linked</span>}
            </div>
          ))}
        </div>
        <div className="flex flex-wrap gap-1">
          {c.shared_aspects.map(a => <Badge key={a} variant="secondary">{a}</Badge>)}
        </div>
        <div className="flex gap-2">
          <Button onClick={onExplain}>Explain overlap</Button>
          <Button variant="outline" onClick={onMerge}>Merge…</Button>
          <Button variant="ghost" onClick={onLink}>Link as related</Button>
        </div>
      </CardContent>
    </Card>
  );
}
