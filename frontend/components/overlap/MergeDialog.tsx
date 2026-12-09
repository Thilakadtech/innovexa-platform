"use client";
import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { overlapApi, type IdeaFields, type MergeDraft } from "@/lib/overlap";

export function MergeDialog({ ideaIds, open, onOpenChange, onMerged, mergedBy }: {
  ideaIds: string[]; open: boolean; onOpenChange: (o: boolean) => void;
  onMerged: (newId: string) => void; mergedBy?: string;
}) {
  const [draft, setDraft] = useState<MergeDraft | null>(null);
  const [form, setForm] = useState<IdeaFields>({ title: "", department: "", description: "", expected_impact: "" });
  const [busy, setBusy] = useState(true);  // mounted fresh (keyed) for each merge, so starts loading
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    overlapApi.mergePreview(ideaIds)
      .then(d => {
        if (cancelled) return;
        setDraft(d);
        setForm({ title: d.title, department: d.department, description: d.description, expected_impact: d.expected_impact });
      })
      .catch(e => { if (!cancelled) setError(e.message); })
      .finally(() => { if (!cancelled) setBusy(false); });
    return () => { cancelled = true; };
  }, [ideaIds.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async () => {
    setBusy(true); setError(null);
    try { const r = await overlapApi.merge(ideaIds, form, mergedBy); onMerged(r.merged_idea_id); onOpenChange(false); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const field = (k: keyof IdeaFields) => ({ value: form[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value }) });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Merge {ideaIds.join(", ")} into one idea</DialogTitle>
          <DialogDescription>
            {draft ? <>AI drafted a combined proposal; edit it before creating. Contributors keep credit: {draft.contributors.join(", ")}.
              The originals stay read-only and point to the new idea, which goes through evaluation and review as normal.</>
              : "Drafting a combined proposal…"}
          </DialogDescription>
        </DialogHeader>
        {busy && !draft ? <div className="flex justify-center py-8"><Loader2 className="h-6 w-6 animate-spin" /></div> : (
          <div className="space-y-3">
            <div><Label htmlFor="m-title">Title</Label><Input id="m-title" {...field("title")} /></div>
            <div><Label htmlFor="m-dept">Department(s)</Label><Input id="m-dept" {...field("department")} /></div>
            <div><Label htmlFor="m-desc">Description</Label><Textarea id="m-desc" rows={6} {...field("description")} /></div>
            <div><Label htmlFor="m-impact">Expected impact</Label><Textarea id="m-impact" rows={3} {...field("expected_impact")} /></div>
            {!!draft?.warnings?.length && <p className="text-sm text-amber-700">{draft.warnings.join(" ")}</p>}
            {draft?.impact_note && <p className="text-xs text-muted-foreground">{draft.impact_note}</p>}
            {!!draft?.kept_from?.length && (
              <ul className="list-disc pl-5 text-xs text-muted-foreground">
                {draft.kept_from.map(k => <li key={k.idea_id}><b>{k.idea_id}</b>: {k.contribution}</li>)}
              </ul>
            )}
            {draft && <p className="text-[11px] text-muted-foreground">Draft: {draft.draft_source}</p>}
          </div>
        )}
        {error && <p className="text-sm text-destructive">{error}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button onClick={submit} disabled={busy || !draft || Object.values(form).some(v => !v.trim())}>
            {busy && draft ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}Create merged idea
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
