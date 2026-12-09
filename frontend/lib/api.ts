"use client"

import type { RoleCode, User } from "./types"

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"

/** The demo user picked on the sign-in screen. Only the id is sent to the backend, which
 *  resolves roles and department itself; roles here are just for showing the right screens. */
export type SessionUser = Pick<User, "id" | "name" | "department" | "roles" | "title" | "tenant_name"> & {
  /** true when signed in with email + password (cookie session), false/absent for demo identities */
  password_login?: boolean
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
  if (hasRole(user, "REV", "SME", "DEP", "LDR")) return "/manager"
  if (hasRole(user, "ADM")) return "/settings"
  if (hasRole(user, "OWN") && !hasRole(user, "REV")) return "/delivery"
  return "/employee"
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
