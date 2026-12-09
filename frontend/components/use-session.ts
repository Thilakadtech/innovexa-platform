"use client"

import { useEffect, useState } from "react"

import { getSession, type SessionUser } from "@/lib/api"

export function useSession() {
  const [user, setUser] = useState<SessionUser | null>(null)
  const [ready, setReady] = useState(false)
  useEffect(() => {
    const sync = () => {
      setUser(getSession())
      setReady(true)
    }
    sync()
    window.addEventListener("idealoop-session", sync)
    window.addEventListener("storage", sync)
    return () => {
      window.removeEventListener("idealoop-session", sync)
      window.removeEventListener("storage", sync)
    }
  }, [])
  return { user, ready }
}
