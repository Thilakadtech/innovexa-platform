"use client"

import { AiSettings } from "@/components/admin/ai-settings"
import { PageHeader } from "@/components/page-header"

export default function PlatformModelsPage() {
  return (
    <div className="max-w-5xl">
      <PageHeader title="Shared AI models" sub="Models every company can use. Keys are encrypted and never shown to companies." />
      <AiSettings platform />
    </div>
  )
}
