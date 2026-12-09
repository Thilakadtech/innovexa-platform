"use client"

import { useRouter } from "next/navigation"
import { useState } from "react"
import { Send, Sparkles } from "lucide-react"

import { EMPTY_IDEA, IdeaForm, ideaPayload, ideaValid, type IdeaFields } from "@/components/idea/idea-form"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { PageHeader } from "@/components/page-header"
import { Card, CardContent, CardFooter } from "@/components/ui/card"
import { apiFetch } from "@/lib/api"
import type { IdeaDetail } from "@/lib/types"

export default function SubmitPage() {
  const router = useRouter()
  const [value, setValue] = useState<IdeaFields>(EMPTY_IDEA)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const submit = async () => {
    setBusy(true)
    setError("")
    try {
      const d = await apiFetch<IdeaDetail>("/api/ideas", { method: "POST", body: JSON.stringify(ideaPayload(value)) })
      router.push(`/ideas/${d.idea.id}?new=1`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Submit an idea" sub="Describe the problem and your idea in plain words. The AI helps you sharpen it afterwards." />
      <Card>
        <CardContent><IdeaForm value={value} onChange={setValue} /></CardContent>
        <CardFooter className="flex-col items-stretch gap-3 border-t pt-6 sm:flex-row sm:items-center sm:justify-between">
          <span className="text-muted-foreground flex items-center gap-1.5 text-xs"><Sparkles className="size-3.5" /> Your original words are always kept.</span>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <Button size="lg" onClick={submit} disabled={!ideaValid(value) || busy}><Send /> {busy ? "Submitting…" : "Submit idea"}</Button>
        </CardFooter>
      </Card>
    </div>
  )
}
