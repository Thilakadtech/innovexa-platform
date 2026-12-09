"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { Check, Copy, Link2, MoreHorizontal, Search, UserPlus, Pencil } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Pagination, usePaged } from "@/components/pagination"
import { Card } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { apiFetch, getSession } from "@/lib/api"
import { ROLE_HELP, ROLE_LABELS } from "@/lib/format"
import { ROLE_MATRIX } from "@/lib/access"

interface Person {
  id: string
  name: string
  email: string | null
  department: string
  title: string
  roles: string[]
  manager_id?: string | null
  manager_name?: string | null
  status: "active" | "invited" | "invite_expired" | "suspended" | "demo"
  invite_expires_at: string | null
}
interface PeopleView { people: Person[]; roles: { code: string; label: string }[]; departments: string[] }

const STATUS: Record<Person["status"], { label: string; v: "success" | "info" | "warning" | "danger" | "neutral" }> = {
  active: { label: "Active", v: "success" },
  invited: { label: "Invited", v: "info" },
  invite_expired: { label: "Invite expired", v: "warning" },
  suspended: { label: "Suspended", v: "danger" },
  demo: { label: "Demo", v: "neutral" },
}

function RolePicker({ roles, value, onChange }: { roles: PeopleView["roles"]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {roles.map((r) => {
        const on = value.includes(r.code)
        return (
          <label key={r.code} className={`flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors ${on ? "border-orange-300 bg-accent" : "hover:bg-muted/60"}`}>
            <Checkbox className="mt-0.5" checked={on} onCheckedChange={(c) => onChange(c ? [...value, r.code] : value.filter((x) => x !== r.code))} />
            <span><span className="block text-sm font-medium">{ROLE_LABELS[r.code] ?? r.label}</span>
              <span className="text-muted-foreground block text-xs">{ROLE_HELP[r.code]}</span></span>
          </label>
        )
      })}
    </div>
  )
}

function RoleChips({ roles }: { roles: string[] }) {
  const shown = roles
  return <div className="flex flex-wrap gap-1">{shown.map((r) => <Badge key={r} variant={r === "ADM" ? "info" : "neutral"}>{ROLE_LABELS[r] ?? r}</Badge>)}</div>
}

const EMPTY = { name: "", email: "", department: "", title: "", roles: ["EMP"] as string[], manager_id: null as string | null }
const NONE = "__none__"

/** Reporting manager: reviews and approves this person's ideas (leadership only above the budget limit). */
function ManagerPicker({ people, self, value, onChange, id }: { people: Person[]; self?: string; value: string | null | undefined; onChange: (v: string | null) => void; id: string }) {
  const options = people.filter((p) => p.id !== self && p.status !== "suspended" && p.roles.some((r) => r !== "ADM"))
  return (
    <Select value={value || NONE} onValueChange={(v) => onChange(v === NONE ? null : v)}>
      <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
      <SelectContent>
        <SelectItem value={NONE}>No manager (a reviewer picks up their ideas)</SelectItem>
        {options.map((p) => <SelectItem key={p.id} value={p.id}>{p.name} · {p.department}</SelectItem>)}
      </SelectContent>
    </Select>
  )
}

/** Company Admin: invite people, assign roles, suspend or reactivate. Nobody is ever deleted. */
export function PeopleCard() {
  const [view, setView] = useState<PeopleView | null>(null)
  const [error, setError] = useState("")
  const [inviting, setInviting] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [link, setLink] = useState<{ name: string; url: string } | null>(null)
  const [editing, setEditing] = useState<Person | null>(null)
  const [busy, setBusy] = useState(false)
  const [q, setQ] = useState("")
  const [role, setRole] = useState("all")
  const [copied, setCopied] = useState(false)
  const me = getSession()?.id

  const load = useCallback(() => {
    apiFetch<PeopleView>("/api/tenant/people").then(setView).catch((e) => setError(e.message))
  }, [])
  useEffect(load, [load])

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError("")
    try { await fn(); load(); return true }
    catch (e) { setError(e instanceof Error ? e.message : "Something went wrong"); return false }
    finally { setBusy(false) }
  }
  const showLink = (name: string, path: string) => { setCopied(false); setLink({ name, url: `${window.location.origin}${path}` }) }

  const shown = useMemo(() => (view?.people ?? []).filter((p) => role === "all" || p.roles.includes(role)).filter((p) =>
    !q || `${p.name} ${p.email} ${p.department} ${p.roles.map((r) => ROLE_LABELS[r]).join(" ")}`.toLowerCase().includes(q.toLowerCase())), [view, q, role])
  const pg = usePaged(shown, `${q}|${role}`)
  const roleCount = (r: string) => (view?.people ?? []).filter((p) => p.roles.includes(r)).length

  if (!view) return <p className="text-muted-foreground text-sm">{error || "Loading…"}</p>
  const noDepts = view.departments.length <= 3

  const actions = (p: Person) => (
    <div className="flex flex-wrap justify-end gap-1">
      <Button size="sm" variant="ghost" onClick={() => setEditing(p)} aria-label={`Edit roles for ${p.name}`}><Pencil /> Edit</Button>
      {(p.status === "invited" || p.status === "invite_expired") && (
        <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(async () => {
          const r = await apiFetch<{ invite_path: string }>(`/api/tenant/people/${p.id}/invite`, { method: "POST" })
          showLink(p.name, r.invite_path)
        })}><Link2 /> New link</Button>
      )}
      {p.id !== me && p.status !== "suspended" && p.status !== "demo" && (
        <Button size="sm" variant="ghost" className="text-destructive" disabled={busy}
          onClick={() => run(() => apiFetch(`/api/tenant/people/${p.id}/suspend`, { method: "POST" }))}>Suspend</Button>
      )}
      {p.status === "suspended" && (
        <Button size="sm" variant="ghost" disabled={busy}
          onClick={() => run(() => apiFetch(`/api/tenant/people/${p.id}/reactivate`, { method: "POST" }))}>Reactivate</Button>
      )}
    </div>
  )

  return (
    <div className="space-y-4">
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      {link && (
        <Alert className="border-blue-200 bg-blue-50">
          <AlertTitle>Invitation link for {link.name}</AlertTitle>
          <AlertDescription>
            <p className="mb-2">Send it to them. It works once and is shown only now.</p>
            <div className="flex w-full flex-col gap-2 sm:flex-row">
              <Input readOnly value={link.url} className="bg-white font-mono text-xs" onFocus={(e) => e.target.select()} aria-label="Invitation link" />
              <Button type="button" variant="outline" onClick={() => { navigator.clipboard?.writeText(link.url); setCopied(true) }}>
                <Copy /> {copied ? "Copied" : "Copy"}
              </Button>
            </div>
          </AlertDescription>
        </Alert>
      )}

      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1 sm:max-w-sm">
          <Search className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search people or roles" className="pl-9" aria-label="Search people" />
        </div>
        <span className="text-muted-foreground text-sm sm:ml-2">{shown.length} of {view.people.length} people</span>
        <Button className="sm:ml-auto" onClick={() => { setForm(EMPTY); setInviting(true) }}><UserPlus /> Invite person</Button>
      </div>
      <div className="no-scrollbar -mx-4 flex gap-2 overflow-x-auto overflow-y-hidden px-4 sm:mx-0 sm:flex-wrap sm:px-0" role="group" aria-label="Filter by role">
        {[["all", "Everyone", view.people.length] as const, ...(["REV", "SME", "DEP", "LDR", "OWN", "ADM"] as const).map((r) => [r, ROLE_LABELS[r], roleCount(r)] as const)].map(([k, l, n]) => (
          <button key={k} type="button" aria-pressed={role === k} onClick={() => setRole(k)}
            className={`focus-visible:ring-ring flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3.5 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none ${role === k ? "bg-navy border-navy text-white" : "bg-card hover:bg-muted"}`}>
            {l}<span className={`text-xs tabular-nums ${role === k ? "text-white/70" : "text-muted-foreground"}`}>{n}</span>
          </button>
        ))}
      </div>

      {/* Desktop table */}
      <Card className="hidden py-0 md:flex">
        <Table>
          <TableHeader><TableRow>
            <TableHead className="pl-5">Name</TableHead><TableHead>Department</TableHead><TableHead>Reports to</TableHead><TableHead>Roles</TableHead>
            <TableHead>Status</TableHead><TableHead className="pr-5 text-right"><span className="sr-only">Actions</span><MoreHorizontal className="ml-auto size-4" aria-hidden /></TableHead>
          </TableRow></TableHeader>
          <TableBody>
            {pg.pageItems.map((p) => (
              <TableRow key={p.id}>
                <TableCell className="pl-5"><div className="flex items-center gap-3">
                  <span className="bg-navy grid size-9 shrink-0 place-items-center rounded-full text-xs font-semibold text-white" aria-hidden>{p.name.split(" ").map((x) => x[0]).join("").slice(0, 2)}</span>
                  <span><span className="block font-medium">{p.name}</span>{p.email && <span className="text-muted-foreground block text-xs">{p.email}</span>}</span></div></TableCell>
                <TableCell>{p.department}</TableCell>
                <TableCell className="text-sm">{p.manager_name ?? <span className="text-muted-foreground">–</span>}</TableCell>
                <TableCell className="max-w-64 whitespace-normal"><RoleChips roles={p.roles} /></TableCell>
                <TableCell><Badge variant={STATUS[p.status].v}>{STATUS[p.status].label}</Badge></TableCell>
                <TableCell className="pr-5">{actions(p)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>

      {/* Phone cards */}
      <ul className="space-y-3 md:hidden">
        {pg.pageItems.map((p) => (
          <li key={p.id} className="bg-card space-y-3 rounded-xl border p-4 shadow-xs">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0"><div className="font-medium">{p.name}</div>
                <div className="text-muted-foreground truncate text-xs">{p.email ? `${p.email} · ` : ""}{p.department}{p.manager_name ? ` · reports to ${p.manager_name}` : ""}</div></div>
              <Badge variant={STATUS[p.status].v}>{STATUS[p.status].label}</Badge>
            </div>
            <RoleChips roles={p.roles} />
            {actions(p)}
          </li>
        ))}
      </ul>
      <Pagination page={pg.page} pages={pg.pages} total={pg.total} onPage={pg.setPage} />

      <Dialog open={inviting} onOpenChange={setInviting}>
        <DialogContent className="max-h-[90vh] overflow-y-auto rounded-2xl sm:max-w-2xl">
          <DialogHeader><DialogTitle>Invite a person</DialogTitle>
            <DialogDescription>Pick what they can do. Employee lets them submit and browse ideas; an administrator-only account sees no ideas.</DialogDescription></DialogHeader>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          {noDepts && <Alert><AlertDescription>Add your departments first (Company profile), so people can be placed in them.</AlertDescription></Alert>}
          <form id="invite-form" className="grid gap-4 sm:grid-cols-2" onSubmit={async (e) => {
            e.preventDefault()
            await run(async () => {
              const r = await apiFetch<{ person: Person; invite_path: string }>("/api/tenant/people", {
                method: "POST", body: JSON.stringify({ ...form, roles: form.roles }),
              })
              showLink(r.person.name, r.invite_path)
              setInviting(false)
            })
          }}>
            <div className="space-y-1.5"><Label htmlFor="p-name">Full name</Label>
              <Input id="p-name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div className="space-y-1.5"><Label htmlFor="p-email">Work email</Label>
              <Input id="p-email" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            <div className="space-y-1.5"><Label htmlFor="p-dept">Department</Label>
              <Select value={form.department} onValueChange={(v) => setForm({ ...form, department: v })}>
                <SelectTrigger id="p-dept" className="w-full"><SelectValue placeholder="Choose" /></SelectTrigger>
                <SelectContent>{view.departments.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
              </Select></div>
            <div className="space-y-1.5"><Label htmlFor="p-title">Job title <span className="text-muted-foreground font-normal">(optional)</span></Label>
              <Input id="p-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
            <div className="space-y-1.5 sm:col-span-2"><Label htmlFor="p-mgr">Reports to</Label>
              <ManagerPicker id="p-mgr" people={view.people} value={form.manager_id} onChange={(manager_id) => setForm({ ...form, manager_id })} />
              <p className="text-muted-foreground text-xs">Their manager reviews and approves their ideas.</p></div>
            <div className="space-y-2 sm:col-span-2"><Label>Roles</Label>
              <RolePicker roles={view.roles} value={form.roles} onChange={(roles) => setForm({ ...form, roles })} /></div>
          </form>
          <DialogFooter>
            <Button variant="outline" onClick={() => setInviting(false)}>Cancel</Button>
            <Button type="submit" form="invite-form" disabled={busy || !form.department || !form.roles.length}>Create invitation</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        {editing && (
          <DialogContent className="max-h-[90vh] overflow-y-auto rounded-2xl sm:max-w-2xl">
            <DialogHeader><DialogTitle>{editing.name}</DialogTitle>
              <DialogDescription>Past reviews keep the role they were made under.</DialogDescription></DialogHeader>
            {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5"><Label htmlFor="e-dept">Department</Label>
                <Select value={editing.department} onValueChange={(v) => setEditing({ ...editing, department: v })}>
                  <SelectTrigger id="e-dept" className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>{Array.from(new Set([editing.department, ...view.departments])).map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
                </Select></div>
              <div className="space-y-1.5"><Label htmlFor="e-title">Job title</Label>
                <Input id="e-title" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} /></div>
              <div className="space-y-1.5 sm:col-span-2"><Label htmlFor="e-mgr">Reports to</Label>
                <ManagerPicker id="e-mgr" people={view.people} self={editing.id} value={editing.manager_id} onChange={(manager_id) => setEditing({ ...editing, manager_id })} />
                <p className="text-muted-foreground text-xs">Applies to ideas they submit from now on. Ideas already in review keep their reviewer.</p></div>
              <div className="space-y-2 sm:col-span-2"><Label>Roles</Label>
                <RolePicker roles={view.roles} value={editing.roles} onChange={(roles) => setEditing({ ...editing, roles })} /></div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setEditing(null)}>Cancel</Button>
              <Button disabled={busy || !editing.roles.length} onClick={async () => {
                const ok = await run(() => apiFetch(`/api/tenant/people/${editing.id}`, { method: "PUT", body: JSON.stringify({
                  department: editing.department, title: editing.title, roles: editing.roles, manager_id: editing.manager_id ?? null }) }))
                if (ok) setEditing(null)
              }}>Save</Button>
            </DialogFooter>
          </DialogContent>
        )}
      </Dialog>
      <RoleMatrix />
    </div>
  )
}

function RoleMatrix() {
  const roles = ["EMP", "REV", "SME", "DEP", "LDR", "OWN", "ADM"] as const
  return (
    <details className="bg-card rounded-xl border">
      <summary className="cursor-pointer px-4 py-3 text-sm font-semibold">What each role can do</summary>
      <div className="overflow-x-auto px-4 pb-4">
        <table className="w-full min-w-[560px] text-sm">
          <thead><tr className="text-muted-foreground text-xs">
            <th className="py-2 text-left font-medium">Can…</th>
            {roles.map((r) => <th key={r} className="px-1 py-2 font-medium">{ROLE_LABELS[r]}</th>)}
          </tr></thead>
          <tbody>{ROLE_MATRIX.map((row) => (
            <tr key={row.area} className="border-t">
              <td className="py-2 pr-2">{row.area}</td>
              {roles.map((r) => <td key={r} className="text-center">{row.roles.includes(r)
                ? <Check className="text-success mx-auto size-4" aria-label="yes" /> : <span className="text-muted-foreground" aria-label="no">–</span>}</td>)}
            </tr>))}
          </tbody>
        </table>
        <p className="text-muted-foreground mt-2 text-xs">Sensitive ideas are only visible to their contributor and the people reviewing them, whatever the role.</p>
      </div>
    </details>
  )
}
