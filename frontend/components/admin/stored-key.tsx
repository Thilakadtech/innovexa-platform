"use client"

import { useState } from "react"
import { Check, Copy, Eye, EyeOff, Loader2, ShieldCheck } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { apiFetch, getSession } from "@/lib/api"

/** The stored API key, masked like a password. Show and Copy need a fresh check: the admin's own password
 *  (or, for a password-less demo identity, an explicit confirmation). Every reveal is written to the audit log. */
export function StoredKey({ credId, hint }: { credId: string; hint: string }) {
  const [value, setValue] = useState<string | null>(null)
  const [visible, setVisible] = useState(false)
  const [asking, setAsking] = useState<"show" | "copy" | null>(null)
  const [password, setPassword] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [copied, setCopied] = useState(false)
  const usesPassword = !!getSession()?.password_login

  const copy = async (v: string) => {
    await navigator.clipboard?.writeText(v)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  const act = (what: "show" | "copy", v: string) => { if (what === "show") setVisible(true); else copy(v) }
  const request = (what: "show" | "copy") => {
    if (value) { if (what === "show") setVisible((x) => !x); else copy(value); return }
    setError(""); setPassword(""); setAsking(what)
  }
  const verify = async () => {
    setBusy(true); setError("")
    try {
      const r = await apiFetch<{ api_key: string }>(`/api/ai/keys/${credId}/reveal`, {
        method: "POST", body: JSON.stringify(usesPassword ? { password } : { confirm: true }),
      })
      setValue(r.api_key)
      act(asking ?? "show", r.api_key)
      setAsking(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not verify")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex gap-2">
        <Input readOnly aria-label="Current API key" spellCheck={false} className="font-mono text-xs"
          type={visible && value ? "text" : "password"} value={value ?? `stored-key-ending-${hint}`} />
        <Button type="button" variant="outline" size="icon" onClick={() => request("show")} aria-label={visible ? "Hide key" : "Show key"}
          title={visible ? "Hide key" : "Show key"}>{visible ? <EyeOff /> : <Eye />}</Button>
        <Button type="button" variant="outline" size="icon" onClick={() => request("copy")} aria-label="Copy key" title="Copy key">
          {copied ? <Check /> : <Copy />}</Button>
      </div>
      <p className="text-muted-foreground text-xs">Ends in ····{hint}. Showing or copying it is recorded in the audit log.</p>
      {asking && (
        <div className="bg-muted/60 space-y-2 rounded-lg border p-3">
          <p className="flex items-center gap-1.5 text-sm font-medium"><ShieldCheck className="size-4" /> Verify it&apos;s you</p>
          {usesPassword ? (
            <Input type="password" autoComplete="current-password" placeholder="Your Innovexa password" aria-label="Your password"
              value={password} onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (password) verify() } }} autoFocus />
          ) : (
            <p className="text-muted-foreground text-xs">Demo identities have no password. Confirm that you want to see this secret key.</p>
          )}
          {error && <p role="alert" className="text-destructive text-xs">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setAsking(null)}>Cancel</Button>
            <Button type="button" size="sm" onClick={verify} disabled={busy || (usesPassword && !password)}>
              {busy && <Loader2 className="animate-spin" />} {usesPassword ? "Verify" : "Yes, show it"}</Button>
          </div>
        </div>
      )}
    </div>
  )
}
