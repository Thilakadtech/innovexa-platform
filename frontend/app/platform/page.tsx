"use client"

import { useCallback, useEffect, useState } from "react"
import { Building, CheckCircle2, Copy, KeyRound, Link2, Pause, Play, Plus, Rocket, Search } from "lucide-react"

import { PageHeader } from "@/components/page-header"
import { Pagination, usePaged } from "@/components/pagination"
import { StatTile } from "@/components/stat-tile"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { apiFetch } from "@/lib/api"
import { fmtDate } from "@/lib/format"

interface TenantRow {
  id: string; name: string; status: "pending_setup" | "active" | "suspended"; is_demo: boolean
  created_at: string; activated_at: string | null; people: number; active_people: number
  admins: { id: string; name: string; email: string | null; status: "active" | "invited" | "demo" }[]
}

const STATUS = {
  pending_setup: { label: "Being set up", v: "warning" as const },
  active: { label: "Live", v: "success" as const },
  suspended: { label: "Suspended", v: "danger" as const },
}

export default function PlatformPage() {
  const [rows, setRows] = useState<TenantRow[] | null>(null)
  const [error, setError] = useState("")
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ name: "", admin_name: "", admin_email: "" })
  const [link, setLink] = useState<{ title: string; url: string } | null>(null)
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [q, setQ] = useState("")
  const [resetting, setResetting] = useState<{ tenant: TenantRow; admin: TenantRow["admins"][number] } | null>(null)

  const load = useCallback(() => {
    apiFetch<{ tenants: TenantRow[] }>("/api/platform/tenants").then((r) => setRows(r.tenants)).catch((e) => setError(e.message))
  }, [])
  useEffect(load, [load])

  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError("")
    try { await fn(); load(); return true }
    catch (e) { setError(e instanceof Error ? e.message : "Something went wrong"); return false }
    finally { setBusy(false) }
  }
  const show = (title: string, path: string) => { setCopied(false); setLink({ title, url: `${window.location.origin}${path}` }) }

  const list = (rows ?? []).filter((t) => !q || t.name.toLowerCase().includes(q.toLowerCase()))
  const pg = usePaged(list, q)
  const count = (s: TenantRow["status"]) => rows?.filter((t) => t.status === s).length ?? "–"

  const actions = (t: TenantRow) => (
    <div className="flex flex-wrap justify-end gap-1">
      {t.admins.some((a) => a.status === "invited") && (
        <Button size="sm" variant="outline" disabled={busy} onClick={() => run(async () => {
          const r = await apiFetch<{ invite_path: string }>(`/api/platform/tenants/${t.id}/admin-invite`, { method: "POST" })
          show(`New admin link for ${t.name}`, r.invite_path)
        })}><Link2 /> Admin link</Button>
      )}
      {t.admins.filter((a) => a.status === "active" && a.email).map((a) => (
        <Button key={a.id} size="sm" variant="outline" disabled={busy || t.status === "suspended"} onClick={() => setResetting({ tenant: t, admin: a })}
          title={`Reset password for ${a.name}`}><KeyRound /> Reset password{t.admins.length > 1 ? ` (${a.name.split(" ")[0]})` : ""}</Button>
      ))}
      {t.status !== "suspended" ? (
        <Button size="sm" variant="ghost" className="text-destructive" disabled={busy || t.is_demo}
          onClick={() => run(async () => { await apiFetch(`/api/platform/tenants/${t.id}/suspend`, { method: "POST" }) })}><Pause /> Suspend</Button>
      ) : (
        <Button size="sm" variant="ghost" disabled={busy}
          onClick={() => run(async () => { await apiFetch(`/api/platform/tenants/${t.id}/restore`, { method: "POST" }) })}><Play /> Restore</Button>
      )}
    </div>
  )
  const none = <span className="text-muted-foreground text-sm">None</span>
  const adminNames = (t: TenantRow) => t.admins.length
    ? t.admins.map((a) => <div key={a.id} className="text-sm">{a.name}{a.status !== "active" && <span className="text-muted-foreground text-xs"> · {a.status === "invited" ? "invited" : "demo"}</span>}</div>)
    : none
  const adminEmails = (t: TenantRow) => t.admins.length
    ? t.admins.map((a) => <div key={a.id} className="text-sm">{a.email ?? <span className="text-muted-foreground">No email (demo)</span>}</div>)
    : none
  const admins = (t: TenantRow) => t.admins.length
    ? t.admins.map((a) => <div key={a.id} className="text-sm">{a.name} <span className="text-muted-foreground text-xs">· {a.email ?? "demo"}{a.status === "invited" ? " · invited" : ""}</span></div>)
    : none

  return (
    <div className="space-y-6">
      <PageHeader title="Companies" sub="Each company is a separate, isolated workspace with its own admin."
        actions={<Button onClick={() => { setForm({ name: "", admin_name: "", admin_email: "" }); setOpen(true) }}><Plus /> New company</Button>} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile icon={Building} label="Companies" value={rows?.length ?? "–"} />
        <StatTile icon={CheckCircle2} tone="teal" label="Live" value={count("active")} />
        <StatTile icon={Rocket} tone="warning" label="Being set up" value={count("pending_setup")} />
        <StatTile icon={Pause} label="Suspended" value={count("suspended")} />
      </div>

      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      {link && (
        <Alert className="border-blue-200 bg-blue-50">
          <AlertTitle>{link.title}</AlertTitle>
          <AlertDescription>
            <p className="mb-2">Send this to the company admin. It works once and is shown only now.</p>
            <div className="flex w-full flex-col gap-2 sm:flex-row">
              <Input readOnly value={link.url} className="bg-white font-mono text-xs" onFocus={(e) => e.target.select()} aria-label="Invitation link" />
              <Button variant="outline" onClick={() => { navigator.clipboard?.writeText(link.url); setCopied(true) }}><Copy /> {copied ? "Copied" : "Copy"}</Button>
            </div>
          </AlertDescription>
        </Alert>
      )}

      <div className="relative sm:max-w-sm">
        <Search className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2" />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search companies" className="pl-9" aria-label="Search companies" />
      </div>

      <Card className="hidden py-0 md:flex">
        <Table>
          <TableHeader><TableRow>
            <TableHead className="pl-5">Company</TableHead><TableHead>Status</TableHead><TableHead>Admin name</TableHead><TableHead>Admin email</TableHead>
            <TableHead className="text-right">People</TableHead><TableHead>Created</TableHead><TableHead className="pr-5"><span className="sr-only">Actions</span></TableHead>
          </TableRow></TableHeader>
          <TableBody>
            {pg.pageItems.map((t) => (
              <TableRow key={t.id}>
                <TableCell className="pl-5"><div className="font-medium">{t.name}</div>{t.is_demo && <Badge variant="neutral" className="mt-1">Fictional demo</Badge>}</TableCell>
                <TableCell><Badge variant={STATUS[t.status].v}>{STATUS[t.status].label}</Badge></TableCell>
                <TableCell>{adminNames(t)}</TableCell>
                <TableCell>{adminEmails(t)}</TableCell>
                <TableCell className="text-right tabular-nums">{t.people}</TableCell>
                <TableCell className="text-muted-foreground text-sm">{fmtDate(t.created_at)}</TableCell>
                <TableCell className="pr-5">{actions(t)}</TableCell>
              </TableRow>
            ))}
            {rows && !list.length && <TableRow><TableCell colSpan={7} className="text-muted-foreground py-10 text-center">No companies yet.</TableCell></TableRow>}
          </TableBody>
        </Table>
      </Card>

      <ul className="space-y-3 md:hidden">
        {pg.pageItems.map((t) => (
          <li key={t.id} className="bg-card space-y-2 rounded-xl border p-4 shadow-xs">
            <div className="flex items-start justify-between gap-2">
              <div className="font-medium">{t.name}</div>
              <Badge variant={STATUS[t.status].v}>{STATUS[t.status].label}</Badge>
            </div>
            <div>{admins(t)}</div>
            <div className="text-muted-foreground text-xs">{t.people} people · created {fmtDate(t.created_at)}</div>
            {actions(t)}
          </li>
        ))}
      </ul>

      <Pagination page={pg.page} pages={pg.pages} total={pg.total} onPage={pg.setPage} />

      <p className="text-muted-foreground text-xs">Platform admins see company status only, never ideas or company data.</p>

      <Dialog open={!!resetting} onOpenChange={(o) => !o && setResetting(null)}>
        <DialogContent className="rounded-2xl">
          <DialogHeader><DialogTitle>Reset admin password?</DialogTitle>
            <DialogDescription>
              {resetting && <>{resetting.admin.name} ({resetting.admin.email}) at {resetting.tenant.name} will be signed out everywhere and their
              current password will stop working. You get a one-time link to send them so they can choose a new password.
              You never see or set their password.</>}
            </DialogDescription></DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setResetting(null)}>Cancel</Button>
            <Button disabled={busy} onClick={async () => {
              if (!resetting) return
              const { tenant, admin } = resetting
              const ok = await run(async () => {
                const r = await apiFetch<{ invite_path: string }>(`/api/platform/tenants/${tenant.id}/admins/${admin.id}/reset-password`, { method: "POST" })
                show(`Password reset link for ${admin.name} (${tenant.name})`, r.invite_path)
              })
              if (ok) setResetting(null)
            }}><KeyRound /> Reset password</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="rounded-2xl">
          <DialogHeader><DialogTitle>New company</DialogTitle>
            <DialogDescription>Creates the workspace and an invitation for its first admin.</DialogDescription></DialogHeader>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <form id="tenant-form" className="space-y-4" onSubmit={async (e) => {
            e.preventDefault()
            await run(async () => {
              const r = await apiFetch<{ tenant: TenantRow; invite_path: string }>("/api/platform/tenants", { method: "POST", body: JSON.stringify(form) })
              show(`Admin invitation for ${r.tenant.name}`, r.invite_path)
              setOpen(false)
            })
          }}>
            <div className="space-y-1.5"><Label htmlFor="t-name">Company name</Label>
              <Input id="t-name" required minLength={2} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5"><Label htmlFor="t-admin">Admin name</Label>
                <Input id="t-admin" required minLength={2} value={form.admin_name} onChange={(e) => setForm({ ...form, admin_name: e.target.value })} /></div>
              <div className="space-y-1.5"><Label htmlFor="t-email">Admin email</Label>
                <Input id="t-email" type="email" required value={form.admin_email} onChange={(e) => setForm({ ...form, admin_email: e.target.value })} /></div>
            </div>
          </form>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" form="tenant-form" disabled={busy}>Create company</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
