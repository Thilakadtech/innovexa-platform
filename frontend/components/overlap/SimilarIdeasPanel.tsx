"use client";
// Shows existing similar ideas while the employee types (calls POST /api/overlap/check).
// Default export takes the 4 idea fields as flat props:  <SimilarIdeasPanel {...value} />
import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { overlapApi, pct, type IdeaFields, type Match } from "@/lib/overlap";
import { DimensionLine } from "./DimensionLine";
import { LevelBadge } from "./LevelBadge";

type CheckDetails = Partial<Record<"problem" | "solution" | "affected_people" | "target_customer", string | null>>;

export function SimilarIdeasPanel({ fields, excludeId, details, debounceMs = 500 }:
  { fields: IdeaFields; excludeId?: string; details?: CheckDetails; debounceMs?: number }) {
  const detailKey = JSON.stringify(details ?? {});
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const enough = fields.title.trim().length + fields.description.trim().length >= 15;

  useEffect(() => {
    if (!enough) return;
    let cancelled = false;
    const t = setTimeout(async () => {
      setLoading(true); setError(null);
      try {
        const r = await overlapApi.check({ ...fields, exclude_id: excludeId, details });
        if (!cancelled) setMatches(r.matches);
      } catch (e) { if (!cancelled) setError((e as Error).message); }
      finally { if (!cancelled) setLoading(false); }
    }, debounceMs);
    return () => { cancelled = true; clearTimeout(t); };
  }, [fields.title, fields.department, fields.description, fields.expected_impact, detailKey, excludeId, enough, debounceMs]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!enough) return null;  // stale matches are hidden, not cleared
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> :
            matches?.length ? <AlertTriangle className="h-4 w-4 text-amber-600" /> : <CheckCircle2 className="h-4 w-4 text-green-600" />}
          Similar ideas
        </CardTitle>
        <CardDescription>
          {error ? <span className="text-destructive">{error}</span> :
            matches?.length ? `${matches.length} existing idea(s) look similar. Consider supporting one instead of submitting a duplicate.` :
            loading ? "Checking existing ideas…" : "No similar ideas found. Looks new."}
        </CardDescription>
      </CardHeader>
      {!!matches?.length && (
        <CardContent className="space-y-3">
          {matches.map(m => (
            <div key={m.idea_id} className="rounded-md border p-3">
              <div className="flex items-center gap-2">
                <LevelBadge level={m.level} />
                <span className="text-sm font-medium">{m.idea_id}</span>
                <Progress value={m.similarity * 100} className="h-1.5 w-24" />
                <span className="text-xs text-muted-foreground">{pct(m.similarity)}</span>
              </div>
              <p className="mt-1 text-sm">{m.title} <span className="text-muted-foreground">· {m.department} · {m.status}</span></p>
              <DimensionLine dims={m.dimensions} />
              <ul className="mt-1 list-disc pl-5 text-xs text-muted-foreground">
                {m.reasons.map(r => <li key={r}>{r}</li>)}
              </ul>
            </div>
          ))}
        </CardContent>
      )}
    </Card>
  );
}

export default function SimilarIdeasPanelDefault(props: IdeaFields & { excludeId?: string; details?: CheckDetails }) {
  const { excludeId, title, department, description, expected_impact, details } = props;
  return <SimilarIdeasPanel fields={{ title, department, description, expected_impact }} excludeId={excludeId} details={details} />;
}
