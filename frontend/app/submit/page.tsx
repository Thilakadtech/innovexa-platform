"use client"

import { useRouter } from "next/navigation"
import { useState } from "react"
import { Send, Sparkles } from "lucide-react"

import { EMPTY_IDEA, IdeaForm, ideaPayload, ideaValid, type IdeaFields } from "@/components/idea/idea-form"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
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
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Submit an idea</h1>
        <p className="text-muted-foreground text-sm">New products, revenue, technology, process or workplace improvements: anything that could help the company.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Your idea</CardTitle>
          <CardDescription className="flex items-center gap-1"><Sparkles className="size-3.5" /> After you submit, the AI coach suggests a sharper title, problem and solution you can accept or ignore. Your original words are always kept.</CardDescription>
        </CardHeader>
        <CardContent><IdeaForm value={value} onChange={setValue} /></CardContent>
        <CardFooter className="flex-col items-stretch gap-3">
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <Button onClick={submit} disabled={!ideaValid(value) || busy} className="self-end"><Send /> {busy ? "Submitting…" : "Submit idea"}</Button>
        </CardFooter>
      </Card>
    </div>
  )
}
