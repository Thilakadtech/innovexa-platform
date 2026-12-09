"use client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { Explanation } from "@/lib/overlap";
import { pct } from "@/lib/overlap";
import { LevelBadge } from "./LevelBadge";

const recLabel = { merge: "Merge", link: "Link as related", keep_separate: "Keep separate" } as const;

export function OverlapExplanation({ x, onMerge, onLink }: { x: Explanation; onMerge: () => void; onLink: () => void }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2 text-base">
          How {x.idea_ids.join(", ")} overlap <LevelBadge level={x.relationship} />
          <Badge>Recommendation: {recLabel[x.recommendation] ?? x.recommendation}</Badge>
        </CardTitle>
        {x.common_goal && <CardDescription className="text-sm text-foreground">{x.common_goal}</CardDescription>}
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <section>
          <h4 className="mb-2 font-medium">Where they overlap</h4>
          <div className="space-y-1">
            {x.overlaps.map(o => (
              <div key={o.aspect} className="grid gap-x-3 gap-y-0.5 border-b py-1 sm:grid-cols-[180px_1fr_auto]">
                <span className="font-medium">{o.aspect}</span><span>{o.detail}</span>
                <span className="text-xs text-muted-foreground">{o.idea_ids?.join(", ")}</span>
              </div>
            ))}
          </div>
        </section>
        <section>
          <h4 className="mb-2 font-medium">What each idea adds</h4>
          {x.differences.map(d => (
            <div key={d.idea_id} className="grid gap-x-3 border-b py-1 sm:grid-cols-[100px_1fr]">
              <span className="font-medium">{d.idea_id}</span><span>{d.unique_contribution}</span>
            </div>
          ))}
        </section>
        {!!x.conflicts?.length && (
          <section>
            <h4 className="mb-2 font-medium">Conflicting design choices</h4>
            <ul className="list-disc pl-5">{x.conflicts.map(c => <li key={c}>{c}</li>)}</ul>
          </section>
        )}
        <section>
          <h4 className="mb-1 font-medium">Why</h4>
          <p className="text-muted-foreground">{x.rationale}</p>
        </section>
        <div className="flex gap-2">
          <Button onClick={onMerge}>Merge these ideas…</Button>
          <Button variant="outline" onClick={onLink}>Link as related</Button>
        </div>
        <Separator />
        <p className="text-xs text-muted-foreground">
          Similarity: {x.pairwise.map(p => `${p.a}↔${p.b} ${pct(p.similarity)}`).join(" · ")}
          {" · "}explanation: {x.explanation_source} · embeddings: {x.embedding_provider}
        </p>
      </CardContent>
    </Card>
  );
}
