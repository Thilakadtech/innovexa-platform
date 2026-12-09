import { cn } from "@/lib/utils"

/** One consistent page heading: a title, at most one short line of context, and optional actions. */
export function PageHeader({ title, sub, actions, eyebrow, className }:
  { title: React.ReactNode; sub?: React.ReactNode; actions?: React.ReactNode; eyebrow?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between", className)}>
      <div className="min-w-0">
        {eyebrow && <div className="text-brand mb-1 text-xs font-semibold tracking-wider uppercase">{eyebrow}</div>}
        <h1 className="text-[26px] leading-tight font-semibold sm:text-[32px]">{title}</h1>
        {sub && <p className="text-muted-foreground mt-1.5 max-w-2xl text-[15px]">{sub}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
