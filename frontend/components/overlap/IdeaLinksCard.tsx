"use client";
// Similar ideas for one saved idea (top 3, permitted only) with overlap type and differences,
// plus its links. Anyone can request a link; a reviewer confirms it. Both records and credit survive.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Link2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { overlapApi, pct, type LinksView, type Match } from "@/lib/overlap";
import { DimensionLine } from "./DimensionLine";
import { LevelBadge } from "./LevelBadge";

const TYPE: Record<string, string> = {
  same_problem: "Same problem", overlapping_solution: "Overlapping solution", complementary: "Complementary",
};

export function IdeaLinksCard({ ideaId, isReviewer }: { ideaId: string; isReviewer: boolean }) {
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [links, setLinks] = useState<LinksView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState<string[]>([]);

  const load = useCallback(() => {
    overlapApi.similar(ideaId).then((r) => setMatches(r.matches)).catch((e: Error) => setError(e.message));
    overlapApi.links(ideaId).then(setLinks).catch(() => {});
  }, [ideaId]);
  useEffect(() => { load(); }, [load]);

  const act = async (p: Promise<unknown>) => { try { await p; load(); } catch (e) { setError((e as Error).message); } };
  const linked = new Set(links?.related.map((l) => l.idea_id) ?? []);
  const shown = (matches ?? []).filter((m) => !dismissed.includes(m.idea_id));
  if (!shown.length && !links?.related.length && !links?.merged_into && !links?.merged_from.length && !error) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Link2 className="size-5" /> Similar &amp; linked ideas</CardTitle>
        <CardDescription>Up to three permitted matches. Linking keeps every original idea and its contributor.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {error && <p className="text-destructive">{error}</p>}
        {links?.merged_into && <p>Merged into <Link className="underline" href={`/ideas/${links.merged_into.idea_id}`}>{links.merged_into.idea_id}</Link>.</p>}
        {!!links?.merged_from.length && <p>Combines {links.merged_from.map((l) => l.idea_id).join(", ")}.</p>}
        {links?.related.map((l) => (
          <div key={l.link_id} className="flex flex-wrap items-center gap-2 rounded-md border p-2">
            <Link className="font-medium underline" href={`/ideas/${l.idea_id}`}>{l.idea_id}</Link>
            {l.relation && <Badge variant="outline">{TYPE[l.relation] ?? l.relation}</Badge>}
            {l.status === "confirmed"
              ? <span className="text-xs text-success">Linked, confirmed by {l.confirmed_by}</span>
              : <span className="text-xs text-amber-700">Link requested by {l.created_by}</span>}
            {l.status === "requested" && isReviewer && <Button size="sm" variant="outline" onClick={() => act(overlapApi.confirm(l.link_id))}>Confirm link</Button>}
          </div>
        ))}
        {shown.filter((m) => !linked.has(m.idea_id)).map((m) => (
          <div key={m.idea_id} className="rounded-md border p-3">
            <div className="flex flex-wrap items-center gap-2">
              <LevelBadge level={m.level} />
              {m.overlap_type && <Badge variant="outline">{TYPE[m.overlap_type]}</Badge>}
              <Link href={`/ideas/${m.idea_id}`} className="font-medium hover:underline">{m.idea_id} {m.title}</Link>
              <span className="text-xs text-muted-foreground">{m.department} · {m.status} · {pct(m.similarity)} {m.strength ? `(${m.strength})` : ""}</span>
            </div>
            <DimensionLine dims={m.dimensions} />
            <ul className="mt-1 list-disc pl-5 text-xs text-muted-foreground">
              {m.reasons.map((r) => <li key={r}>{r}</li>)}
              {m.differences?.map((r) => <li key={r}>{r}</li>)}
            </ul>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => act(overlapApi.link(ideaId, m.idea_id, m.suggested_action))}>
                {isReviewer ? "Link (confirmed)" : "Request link"}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setDismissed([...dismissed, m.idea_id])}>Dismiss</Button>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
