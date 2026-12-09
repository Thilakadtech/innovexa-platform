"use client"

import { useCallback, useEffect, useState } from "react"
import { Copy, UserPlus } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { apiFetch, getSession } from "@/lib/api"
import { fmtDate, ROLE_LABELS } from "@/lib/format"

interface Person {
  id: string
  name: string
  email: string | null
  department: string
  title: string
  roles: string[]
  status: "active" | "invited" | "invite_expired" | "suspended" | "demo"
  invite_expires_at: string | null
}
interface PeopleView { people: Person[]; roles: { code: string; label: string }[]; departments: string[] }

const STATUS: Record<Person["status"], { label: string; cls: string }> = {
  active: { label: "Active", cls: "border-emerald-200 bg-emerald-50 text-emerald-800" },
  invited: { label: "Invited", cls: "border-sky-200 bg-sky-50 text-sky-800" },
  invite_expired: { label: "Invite expired", cls: "border-amber-200 bg-amber-50 text-amber-800" },
  suspended: { label: "Suspended", cls: "border-red-200 bg-red-50 text-red-800" },
  demo: { label: "Demo identity", cls: "" },
}

function RolePicker({ roles, value, onChange }: { roles: PeopleView["roles"]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="flex flex-wrap gap-3">
      {roles.filter((r) => r.code !== "EMP").map((r) => (
        <label key={r.code} className="flex items-center gap-1.5 text-sm">
          <Checkbox checked={value.includes(r.code)}
            onCheckedChange={(c) => onChange(c ? [...value, r.code] : value.filter((x) => x !== r.code))} />
          {r.label}
        </label>
      ))}
    </div>
  )
}

/** Company Admin: invite people, change roles, suspend or reactivate. Nobody is ever deleted. */
export function PeopleCard() {
  const [view, setView] = useState<PeopleView | null>(null)
  const [error, setError] = useState("")
  const [form, setForm] = useState({ name: "", email: "", department: "", title: "", roles: [] as string[] })
  const [link, setLink] = useState<{ name: string; url: string } | null>(null)
  const [editing, setEditing] = useState<Person | null>(null)
  const [busy, setBusy] = useState(false)
  const me = getSession()?.id

  const load = useCallback(() => {
    apiFetch<PeopleView>("/api/tenant/people").then(setView).catch((e) => setError(e.message))
  }, [])
  useEffect(load, [load])

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError("")
    try {
      await fn()
      load()
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong")
    } finally {
      setBusy(false)
    }
  }

  const showLink = (name: string, path: string) =>
    setLink({ name, url: `${window.location.origin}${path}` })

  const invite = (e: React.FormEvent) => {
    e.preventDefault()
    run(async () => {
      const r = await apiFetch<{ person: Person; invite_path: string }>("/api/tenant/people", {
        method: "POST", body: JSON.stringify({ ...form, roles: ["EMP", ...form.roles] }),
      })
      showLink(r.person.name, r.invite_path)
      setForm({ name: "", email: "", department: form.department, title: "", roles: [] })
    })
  }

  if (!view) return <p className="text-muted-foreground text-sm">{error || "Loading people…"}</p>

  return (
    <div className="space-y-6">
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      {link && (
        <Alert className="border-sky-200 bg-sky-50">
          <AlertTitle>Invitation link for {link.name}</AlertTitle>
          <AlertDescription>
            <p className="mb-2">Send this link to them yourself. It works once and is shown only now.</p>
            <div className="flex gap-2">
              <Input readOnly value={link.url} className="bg-white font-mono text-xs" onFocus={(e) => e.target.select()} />
              <Button type="button" variant="outline" size="sm" onClick={() => navigator.clipboard?.writeText(link.url)}>
                <Copy /> Copy
              </Button>
            </div>
          </AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><UserPlus className="size-4" /> Invite a person</CardTitle>
          <CardDescription>Everyone is an Employee. Add any other roles they need. Roles can be changed later.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={invite} className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5"><Label htmlFor="p-name">Full name</Label>
              <Input id="p-name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div className="space-y-1.5"><Label htmlFor="p-email">Work email</Label>
              <Input id="p-email" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            <div className="space-y-1.5"><Label>Department</Label>
              <Select value={form.department} onValueChange={(v) => setForm({ ...form, department: v })}>
                <SelectTrigger className="w-full"><SelectValue placeholder="Choose a department" /></SelectTrigger>
                <SelectContent>{view.departments.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
              </Select></div>
            <div className="space-y-1.5"><Label htmlFor="p-title">Job title (optional)</Label>
              <Input id="p-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
            <div className="space-y-1.5 sm:col-span-2"><Label>Extra roles</Label>
              <RolePicker roles={view.roles} value={form.roles} onChange={(roles) => setForm({ ...form, roles })} /></div>
            <div className="sm:col-span-2">
              <Button type="submit" disabled={busy || !form.department}>Create invitation</Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>People</CardTitle>
          <CardDescription>Changes are logged. Suspending someone signs them out everywhere and keeps everything they wrote.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader><TableRow>
              <TableHead>Name</TableHead><TableHead>Department</TableHead><TableHead>Roles</TableHead>
              <TableHead>Status</TableHead><TableHead className="text-right">Actions</TableHead>
            </TableRow></TableHeader>
            <TableBody>
              {view.people.map((p) => (
                <TableRow key={p.id}>
                  <TableCell><div className="font-medium">{p.name}</div><div className="text-muted-foreground text-xs">{p.email ?? "no email"}</div></TableCell>
                  <TableCell>{p.department}</TableCell>
                  <TableCell><div className="flex flex-wrap gap-1">
                    {p.roles.filter((r) => r !== "EMP" || p.roles.length === 1).map((r) =>
                      <Badge key={r} variant="outline" className="px-1.5 py-0 text-[10px]">{ROLE_LABELS[r] ?? r}</Badge>)}
                  </div></TableCell>
                  <TableCell>
                    <Badge variant="outline" className={STATUS[p.status].cls}>{STATUS[p.status].label}</Badge>
                    {p.status === "invited" && p.invite_expires_at &&
                      <div className="text-muted-foreground mt-0.5 text-[11px]">until {fmtDate(p.invite_expires_at)}</div>}
                  </TableCell>
                  <TableCell className="space-x-1 text-right whitespace-nowrap">
                    <Button size="sm" variant="ghost" onClick={() => setEditing(p)} disabled={p.id === me && false}>Edit</Button>
                    {(p.status === "invited" || p.status === "invite_expired") && (
                      <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(async () => {
                        const r = await apiFetch<{ invite_path: string }>(`/api/tenant/people/${p.id}/invite`, { method: "POST" })
                        showLink(p.name, r.invite_path)
                      })}>New link</Button>
                    )}
                    {p.id !== me && p.status !== "suspended" && (
                      <Button size="sm" variant="ghost" className="text-destructive" disabled={busy}
                        onClick={() => run(() => apiFetch(`/api/tenant/people/${p.id}/suspend`, { method: "POST" }))}>Suspend</Button>
                    )}
                    {p.status === "suspended" && (
                      <Button size="sm" variant="ghost" disabled={busy}
                        onClick={() => run(() => apiFetch(`/api/tenant/people/${p.id}/reactivate`, { method: "POST" }))}>Reactivate</Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {editing && (
        <Card className="border-primary/40">
          <CardHeader><CardTitle className="text-base">Edit {editing.name}</CardTitle>
            <CardDescription>Past reviews and decisions keep the role and name they were made under.</CardDescription></CardHeader>
          <CardContent className="space-y-3">
            <div className="space-y-1.5"><Label>Department</Label>
              <Select value={editing.department} onValueChange={(v) => setEditing({ ...editing, department: v })}>
                <SelectTrigger className="w-full sm:w-72"><SelectValue /></SelectTrigger>
                <SelectContent>{view.departments.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
              </Select></div>
            <div className="space-y-1.5"><Label htmlFor="e-title">Job title</Label>
              <Input id="e-title" className="sm:w-72" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} /></div>
            <div className="space-y-1.5"><Label>Roles</Label>
              <RolePicker roles={view.roles} value={editing.roles} onChange={(roles) => setEditing({ ...editing, roles })} /></div>
            <div className="flex gap-2">
              <Button disabled={busy} onClick={() => run(async () => {
                await apiFetch(`/api/tenant/people/${editing.id}`, { method: "PUT", body: JSON.stringify({
                  department: editing.department, title: editing.title, roles: editing.roles }) })
                setEditing(null)
              })}>Save</Button>
              <Button variant="outline" onClick={() => setEditing(null)}>Cancel</Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
