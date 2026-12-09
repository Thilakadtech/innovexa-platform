import Link from "next/link"

import { cn } from "@/lib/utils"

/** A compact KPI tile. Optional link makes the whole tile a target. */
export function StatTile({ label, value, hint, href, icon: Icon, tone = "default" }: {
  label: string; value: React.ReactNode; hint?: string; href?: string; icon?: React.ElementType
  tone?: "default" | "brand" | "teal" | "warning"
}) {
  const ring = { default: "bg-muted text-navy", brand: "bg-accent text-[#C2410C]", teal: "bg-secondary text-[#0B5F57]", warning: "bg-[#FFF4DA] text-warning" }[tone]
  const body = (
    <div className="bg-card flex h-full items-start gap-3 rounded-xl border p-4 shadow-xs transition-shadow sm:p-5">
      {Icon && <span className={cn("grid size-10 shrink-0 place-items-center rounded-lg", ring)}><Icon className="size-5" /></span>}
      <div className="min-w-0">
        <div className="text-muted-foreground text-sm">{label}</div>
        <div className="text-2xl font-semibold tabular-nums">{value}</div>
        {hint && <div className="text-muted-foreground truncate text-xs">{hint}</div>}
      </div>
    </div>
  )
  return href ? (
    <Link href={href} className="block rounded-xl hover:[&>div]:shadow-md focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">{body}</Link>
  ) : body
}
