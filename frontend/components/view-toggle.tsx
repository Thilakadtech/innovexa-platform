"use client"

import { cn } from "@/lib/utils"

/** Segmented control for switching between views of the same list (for example cards, board, list). */
export function ViewToggle<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string; icon: React.ElementType }[]; label: string
}) {
  return (
    <div role="radiogroup" aria-label={label} className="bg-muted inline-flex h-10 items-center rounded-xl p-1">
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={cn("focus-visible:ring-ring flex h-8 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none",
            value === o.value ? "bg-card text-navy shadow-xs" : "text-muted-foreground hover:text-navy")}>
          <o.icon className="size-4" aria-hidden /><span className="hidden sm:inline">{o.label}</span><span className="sr-only sm:hidden">{o.label}</span>
        </button>
      ))}
    </div>
  )
}

/** Remember a view choice per page on this device. */
export function storedView<T extends string>(key: string, fallback: T, allowed: readonly T[]): T {
  if (typeof window === "undefined") return fallback
  const v = localStorage.getItem(`innovexa:view:${key}`) as T | null
  return v && allowed.includes(v) ? v : fallback
}
export function saveView(key: string, v: string) {
  localStorage.setItem(`innovexa:view:${key}`, v)
}
