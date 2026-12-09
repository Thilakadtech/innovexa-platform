import { cn } from "@/lib/utils"

/** Innovexa symbol + wordmark. The wordmark is live text so it renders in the brand font. */
export function BrandMark({ className, sub, dark }: { className?: string; sub?: string | null; dark?: boolean }) {
  return (
    <span className={cn("flex min-w-0 items-center gap-2.5", className)}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={dark ? "/brand/symbol-dark.svg" : "/brand/symbol.svg"} alt="" width={34} height={22} className="h-[22px] w-[34px] shrink-0" />
      <span className="min-w-0">
        <span className={cn("block text-[17px] leading-tight font-semibold tracking-tight", dark ? "text-white" : "text-navy")}>Innovexa</span>
        {sub && <span className={cn("block truncate text-xs", dark ? "text-white/70" : "text-muted-foreground")} title={sub}>{sub}</span>}
      </span>
    </span>
  )
}
