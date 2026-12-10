"use client";
// Manager view: overlap clusters across all ideas, AI explanation, merge or link.
import { PageHeader } from "@/components/page-header";
import { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { getSession } from "@/lib/api";
import { overlapApi, type ClustersResponse, type EngineStatus, type Explanation } from "@/lib/overlap";
import { ClusterCard } from "@/components/overlap/ClusterCard";
import { MergeDialog } from "@/components/overlap/MergeDialog";
import { OverlapExplanation } from "@/components/overlap/OverlapExplanation";

export default function OverlapPage() {
  const [data, setData] = useState<ClustersResponse | null>(null);
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [explaining, setExplaining] = useState(false);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [mergeIds, setMergeIds] = useState<string[] | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const me = typeof window !== "undefined" ? getSession()?.name : undefined;

  const [engine, setEngine] = useState<EngineStatus | null>(null);
  const [testing, setTesting] = useState(false);
  const testEngine = async () => {
    setTesting(true);
    try { setEngine(await overlapApi.status()); }
    catch (e) { setEngine({ embedding_provider: "unknown", model: null, ok: false, error: (e as Error).message }); }
    finally { setTesting(false); }
  };

  const [tick, setTick] = useState(0);
  const load = useCallback(() => setTick(t => t + 1), []);
  useEffect(() => {
    let cancelled = false;
    overlapApi.clusters()
      .then(c => {
        if (cancelled) return;
        setError(null);
        setData(c);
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
    <div className="space-y-6">
      <PageHeader title="Duplicates" sub="Ideas that look alike. Compare them, then merge or link them as related."
        actions={<Button variant="outline" onClick={load}><RefreshCw />Re-scan</Button>} />
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span>
          Compared with: {!data ? "…" : !data.provider ? "not enough ideas yet" :
            data.provider.startsWith("local") ? "offline word matching (no Gemini key on the server)" :
            `${data.provider.split(":")[0] === "gemini" ? "Gemini" : data.provider.split(":")[0]} embeddings (${data.provider.split(":").slice(1).join(":")})`}
        </span>
        <Button size="sm" variant="ghost" className="h-6 px-2 text-xs" onClick={testEngine} disabled={testing}>
          {testing ? <Loader2 className="h-3 w-3 animate-spin" /> : null}Test connection
        </Button>
        {engine && (engine.ok
          ? <span className="text-success">Working: {engine.embedding_provider === "local" ? engine.model : `${engine.embedding_provider} ${engine.model} answered`}</span>
          : <span className="text-destructive">Not working: {engine.error}</span>)}
      </div>
      {notice && <Alert><AlertDescription>{notice}</AlertDescription></Alert>}
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}

      <div className="space-y-4">
          {!data ? <div className="flex justify-center py-16"><Loader2 className="h-6 w-6 animate-spin" /></div> :
            data.clusters.length === 0 ? <Card><CardContent className="py-10 text-center text-muted-foreground">No look-alike ideas right now. New submissions are checked automatically.</CardContent></Card> :
            data.clusters.map((c, i) => {
              const key = c.idea_ids.join();
              return (
                <div key={key} className="space-y-3">
                  <ClusterCard c={c} n={i + 1}
                    onExplain={() => { setOpenKey(key); explain(c.idea_ids); }} onMerge={() => setMergeIds(c.idea_ids)} onLink={() => linkAll(c.idea_ids)} />
                  {openKey === key && explaining && <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />Comparing…</div>}
                  {openKey === key && explanation && <OverlapExplanation x={explanation} onMerge={() => setMergeIds(explanation.idea_ids)} onLink={() => linkAll(explanation.idea_ids)} />}
                </div>
              );
            })}
      </div>

      {mergeIds && <MergeDialog key={mergeIds.join()} ideaIds={mergeIds} open onOpenChange={o => !o && setMergeIds(null)}
        mergedBy={me}
        onMerged={id => { setNotice(`Created ${id} from ${mergeIds?.join(", ")}. It is now in the review queue as Submitted.`); setExplanation(null); load(); }} />}
    </div>
  );
}
