"use client"

import { useEffect, useState } from "react"
import { Plus, X } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { apiFetch } from "@/lib/api"

/** The company's own departments: used for ideas, routing and people. */
export function DepartmentsCard() {
  const [list, setList] = useState<string[] | null>(null)
  const [draft, setDraft] = useState("")
  const [msg, setMsg] = useState("")
  const [error, setError] = useState("")
  const [dirty, setDirty] = useState(false)

  useEffect(() => {
    apiFetch<{ departments: string[] }>("/api/tenant/departments").then((r) => setList(r.departments)).catch((e) => setError(e.message))
  }, [])

  const add = () => {
    const parts = draft.split(",").map((x) => x.trim()).filter(Boolean)
    if (!parts.length || !list) return
    setList([...list, ...parts.filter((p) => !list.some((l) => l.toLowerCase() === p.toLowerCase()))])
    setDraft(""); setDirty(true); setMsg("")
  }
  const save = async () => {
    setError(""); setMsg("")
    try {
      const r = await apiFetch<{ departments: string[] }>("/api/tenant/departments", { method: "PUT", body: JSON.stringify({ departments: list }) })
      setList(r.departments); setDirty(false); setMsg("Saved")
    } catch (e) { setError((e as Error).message) }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Departments</CardTitle>
        <CardDescription>Where ideas come from and who reviews them.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        {list && list.length === 0 && <p className="text-muted-foreground text-sm">No departments yet.</p>}
        <ul className="flex flex-wrap gap-2" aria-label="Departments">
          {list?.map((d) => (
            <li key={d} className="bg-muted flex items-center gap-1 rounded-full py-1 pr-1 pl-3 text-sm">
              {d}
              <button type="button" aria-label={`Remove ${d}`} className="hover:bg-background grid size-6 cursor-pointer place-items-center rounded-full"
                onClick={() => { setList(list.filter((x) => x !== d)); setDirty(true); setMsg("") }}><X className="size-3.5" /></button>
            </li>
          ))}
        </ul>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); add() }}>
          <Input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Add a department (comma-separate several)" aria-label="New department" className="max-w-md" />
          <Button type="submit" variant="outline" disabled={!draft.trim()}><Plus /> Add</Button>
        </form>
      </CardContent>
      <CardFooter className="justify-between gap-3">
        <span className="text-success text-sm">{msg}</span>
        <Button onClick={save} disabled={!dirty || !list?.length}>Save departments</Button>
      </CardFooter>
    </Card>
  )
}
