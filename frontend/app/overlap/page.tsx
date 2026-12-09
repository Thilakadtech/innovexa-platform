"use client";
// Manager view: overlap clusters across all ideas, AI explanation, merge or link.
import { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { getSession } from "@/lib/api";
import { overlapApi, type ClustersResponse, type Explanation, type IdeaFields } from "@/lib/overlap";
import { ClusterCard } from "@/components/overlap/ClusterCard";
import { MergeDialog } from "@/components/overlap/MergeDialog";
import { OverlapExplanation } from "@/components/overlap/OverlapExplanation";
import { SimilarIdeasPanel } from "@/components/overlap/SimilarIdeasPanel";

export default function OverlapPage() {
  const [data, setData] = useState<ClustersResponse | null>(null);
  const [cfg, setCfg] = useState<string>("");
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [explaining, setExplaining] = useState(false);
  const [mergeIds, setMergeIds] = useState<string[] | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<IdeaFields>({
    title: "Book test servers from chat", department: "QA",
    description: "Let testers reserve a staging environment for a time slot so nobody deploys over their test run.",
    expected_impact: "Fewer broken regression runs.",
  });
  const me = typeof window !== "undefined" ? getSession()?.name : undefined;

  const [tick, setTick] = useState(0);
  const load = useCallback(() => setTick(t => t + 1), []);
  useEffect(() => {
    let cancelled = false;
    Promise.all([overlapApi.clusters(), overlapApi.config()])
      .then(([c, conf]) => {
        if (cancelled) return;
        setError(null);
        setData(c);
        setCfg(`embeddings: ${conf.embedding_provider} · explanations: ${conf.llm_provider === "none" ? "heuristic" : conf.llm_provider}`);
      })
      .catch(e => { if (!cancelled) setError((e as Error).message); });
    return () => { cancelled = true; };
  }, [tick]);

  const explain = async (ids: string[]) => {
    setExplaining(true); setExplanation(null); setError(null);
    try { setExplanation(await overlapApi.explain(ids)); } catch (e) { setError((e as Error).message); }
    finally { setExplaining(false); }
  };
  const linkAll = async (ids: string[]) => {
    try {
      for (const id of ids.slice(1)) await overlapApi.link(ids[0], id, "Linked from overlap review", me);
      setNotice(`Linked ${ids.join(", ")} as related. They stay separate ideas.`); load();
    } catch (e) { setError((e as Error).message); }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">Duplicate & overlap detection</h1>
        {cfg && <Badge variant="outline">{cfg}</Badge>}
        <div className="flex-1" />
        <Button variant="outline" onClick={load}><RefreshCw className="mr-2 h-4 w-4" />Re-scan</Button>
      </div>
      {notice && <Alert><AlertDescription>{notice}</AlertDescription></Alert>}
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}

      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Try a new idea</CardTitle>
              <CardDescription>Employees see similar ideas while they type, before submitting.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(["title", "department"] as const).map(k => (
                <div key={k}><Label className="capitalize">{k}</Label>
                  <Input value={draft[k]} onChange={e => setDraft({ ...draft, [k]: e.target.value })} /></div>
              ))}
              <div><Label>Description</Label>
                <Textarea rows={4} value={draft.description} onChange={e => setDraft({ ...draft, description: e.target.value })} /></div>
              <div><Label>Expected impact</Label>
                <Input value={draft.expected_impact} onChange={e => setDraft({ ...draft, expected_impact: e.target.value })} /></div>
            </CardContent>
          </Card>
          <SimilarIdeasPanel fields={draft} />
        </div>

        <div className="space-y-4">
          {!data ? <div className="flex justify-center py-16"><Loader2 className="h-6 w-6 animate-spin" /></div> :
            data.clusters.length === 0 ? <Card><CardContent className="py-10 text-center text-muted-foreground">No overlapping ideas right now.</CardContent></Card> :
            data.clusters.map((c, i) => (
              <ClusterCard key={c.idea_ids.join()} c={c} n={i + 1}
                onExplain={() => explain(c.idea_ids)} onMerge={() => setMergeIds(c.idea_ids)} onLink={() => linkAll(c.idea_ids)} />
            ))}
          {explaining && <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />Analysing overlap…</div>}
          {explanation && <OverlapExplanation x={explanation} onMerge={() => setMergeIds(explanation.idea_ids)} onLink={() => linkAll(explanation.idea_ids)} />}
          {data?.provider && (
            <p className="text-xs text-muted-foreground">
              Embeddings: {data.provider} · thresholds: duplicate {data.thresholds.duplicate}, overlapping {data.thresholds.overlapping}
            </p>
          )}
        </div>
      </div>

      {mergeIds && <MergeDialog key={mergeIds.join()} ideaIds={mergeIds} open onOpenChange={o => !o && setMergeIds(null)}
        mergedBy={me}
        onMerged={id => { setNotice(`Created ${id} from ${mergeIds?.join(", ")}. It is now in the review queue as Submitted.`); setExplanation(null); load(); }} />}
    </div>
  );
}
