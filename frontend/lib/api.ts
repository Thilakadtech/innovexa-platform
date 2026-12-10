"use client"

import type { RoleCode, User } from "./types"

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

/** The demo user picked on the sign-in screen. Only the id is sent to the backend, which
 *  resolves roles and department itself; roles here are just for showing the right screens. */
export type SessionUser = Pick<User, "id" | "name" | "department" | "roles" | "title" | "tenant_name"> & {
  /** true when signed in with email + password (cookie session), false/absent for demo identities */
  password_login?: boolean
  /** pending_setup until an admin launches the workspace (drives the one-time setup wizard) */
  tenant_status?: string | null
  /** true when someone reports to this person: they review and approve their team's ideas */
  is_manager?: boolean
  /** true when this person sits on an innovation programme's review panel */
  is_panel?: boolean
  /** innovation programmes open for submissions in this company */
  programmes_open?: { key: string; name: string }[]
  /** the optional programme layer (panel, rewards) is switched on for this server */
  programmes_enabled?: boolean
}

const KEY = "idealoop.user.v2"

export function getSession(): SessionUser | null {
  if (typeof window === "undefined") return null
  try {
    const raw = window.localStorage.getItem(KEY)
    const u = raw ? (JSON.parse(raw) as SessionUser) : null
    return u && u.id && Array.isArray(u.roles) ? u : null
  } catch {
    return null
  }
}

export function setSession(user: SessionUser | null) {
  if (user) window.localStorage.setItem(KEY, JSON.stringify(user))
  else window.localStorage.removeItem(KEY)
  window.dispatchEvent(new Event("idealoop-session"))
}

/** Sign out: ends the server session (if any) and forgets the local user. */
export async function signOut() {
  try {
    await apiFetch("/api/auth/logout", { method: "POST" })
  } catch {
    // already signed out
  }
  setSession(null)
}

export function hasRole(user: SessionUser | null | undefined, ...roles: RoleCode[]) {
  return !!user && roles.some((r) => user.roles.includes(r))
}

/** Where a user lands after sign-in. */
export function homeFor(user: SessionUser) {
  if (hasRole(user, "PLT") && !hasRole(user, "EMP", "ADM")) return "/platform"
  if (hasRole(user, "ADM") && user.tenant_status === "pending_setup") return "/settings?tab=setup"
  return "/home"
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

/**
 * Fetch JSON from the Innovexa backend. Sends the demo identity (X-User-Id) and throws
 * ApiError with the backend's message on non-2xx responses.
 */
export async function apiFetch<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const user = getSession()
  const headers = new Headers(init.headers)
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json")
  // Demo identities send X-User-Id; password sign-ins use the HttpOnly session cookie instead.
  if (user && !user.password_login) headers.set("X-User-Id", user.id)
  headers.set("X-Requested-With", "fetch") // CSRF guard for cookie-authenticated writes
  const res = await fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store", credentials: "include" })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined") setSession(null)
    const detail = data?.detail
    const msg = typeof detail === "string" ? detail : Array.isArray(detail)
      ? detail.map((d: { loc?: string[]; msg: string }) => `${d.loc?.slice(-1)[0] ?? ""}: ${d.msg}`).join("; ")
      : res.statusText
    throw new ApiError(res.status, msg)
  }
  return data as T
}

/** Fetch a protected file as a Blob (the identity header or session cookie is sent, so a plain link won't do). */
export async function apiBlob(path: string): Promise<Blob> {
  const user = getSession()
  const headers = new Headers({ "X-Requested-With": "fetch" })
  if (user && !user.password_login) headers.set("X-User-Id", user.id)
  const res = await fetch(`${API_URL}${path}`, { headers, credentials: "include", cache: "no-store" })
  if (!res.ok) {
    let msg = "Download failed"
    try { const d = await res.json(); if (typeof d?.detail === "string") msg = d.detail } catch { /* not JSON */ }
    throw new ApiError(res.status, msg)
  }
  return res.blob()
}

/** Download a protected file. */
export async function apiDownload(path: string, filename: string) {
  const url = URL.createObjectURL(await apiBlob(path))
  const a = document.createElement("a")
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export interface Attachment {
  id: string
  purpose: "idea" | "company" | "problem"
  idea_id: string | null
  filename: string
  content_type: string
  size: number
  text_chars: number
  note: string | null
  uploaded_by: string
  created_at: string
}

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result).split(",", 2)[1] ?? "")
    r.onerror = () => reject(new Error("Could not read the file"))
    r.readAsDataURL(file)
  })
}

export async function uploadFile(file: File, purpose: "idea" | "company" | "problem"): Promise<Attachment> {
  const data_base64 = await toBase64(file)
  return apiFetch<Attachment>("/api/files", {
    method: "POST", body: JSON.stringify({ filename: file.name, content_type: file.type, data_base64, purpose }),
  })
}
