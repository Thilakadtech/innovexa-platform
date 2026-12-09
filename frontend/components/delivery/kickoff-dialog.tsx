"use client";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { apiFetch } from "@/lib/api";
import { deliveryApi, type ApprovedIdea } from "@/lib/delivery";
import type { User } from "@/lib/types";

/** Authorised approver assigns one lead owner, contributors, target date and a resource note (PRD FR-15). */
export function KickoffDialog({ idea, onCreated }: { idea: ApprovedIdea; onCreated: (id: number) => void }) {
  const [open, setOpen] = useState(false);
  const [users, setUsers] = useState<User[]>([]);
  const [owner, setOwner] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open && !users.length) apiFetch<User[]>("/api/users").then(setUsers).catch(() => {}); }, [open, users.length]);
  const owners = [...users].sort((a, b) => Number(b.roles.includes("OWN")) - Number(a.roles.includes("OWN")));

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true); setError(null);
    try {
      const i = await deliveryApi.createInitiative({
        title: String(f.get("title")), source_idea_ids: idea.id, owner_id: owner,
        contributors: String(f.get("contributors") ?? ""), resource_note: String(f.get("resource_note") ?? ""),
        sponsor: String(f.get("sponsor") ?? ""), target_date: (f.get("target_date") as string) || undefined,
      });
      setOpen(false); onCreated(i.id);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  if (!idea.can_assign) return <span className="text-xs text-muted-foreground">Approver assigns owner</span>;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button size="sm" variant="outline">Assign owner</Button></DialogTrigger>
      <DialogContent>
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Start delivery for {idea.id}</DialogTitle>
            <DialogDescription>The lead owner then adds milestones, a baseline and a target before starting implementation.</DialogDescription>
          </DialogHeader>
          <div className="grid gap-2"><Label htmlFor="title">Initiative name</Label><Input id="title" name="title" defaultValue={idea.title ?? idea.id} required /></div>
          <div className="grid gap-2"><Label>Lead owner</Label>
            <Select value={owner} onValueChange={setOwner}>
              <SelectTrigger className="w-full"><SelectValue placeholder="Choose a person" /></SelectTrigger>
              <SelectContent>{owners.map((u) => <SelectItem key={u.id} value={u.id}>{u.name} · {u.department}{u.roles.includes("OWN") ? " · owner" : ""}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="grid gap-2"><Label htmlFor="contributors">Contributors</Label><Input id="contributors" name="contributors" placeholder="Names, comma-separated" /></div>
          <div className="grid gap-2"><Label htmlFor="resource_note">Resource commitment</Label><Input id="resource_note" name="resource_note" placeholder="e.g. 1 analyst for 4 weeks" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div className="grid gap-2"><Label htmlFor="sponsor">Sponsor</Label><Input id="sponsor" name="sponsor" /></div>
            <div className="grid gap-2"><Label htmlFor="target_date">Target date</Label><Input id="target_date" name="target_date" type="date" /></div>
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <DialogFooter><Button type="submit" disabled={busy || !owner}>Assign &amp; create initiative</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
