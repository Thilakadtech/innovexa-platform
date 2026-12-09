import { Badge } from "@/components/ui/badge";
import type { Health } from "@/lib/delivery";

// Status colours always ship with an icon and a label, never colour alone.
export const HEALTH: Record<Health, { label: string; icon: string; dot: string }> = {
  on_track: { label: "On track", icon: "✓", dot: "bg-[#0aac23]" },
  at_risk: { label: "At risk", icon: "!", dot: "bg-[#fbb315]" },
  blocked: { label: "Blocked", icon: "■", dot: "bg-[#dc3c3d]" },
  not_started: { label: "Not started", icon: "○", dot: "bg-muted-foreground" },
  completed: { label: "Completed", icon: "★", dot: "bg-primary" },
};

export function HealthBadge({ health }: { health: Health }) {
  const h = HEALTH[health];
  return (
    <Badge variant="outline" className="gap-1.5 whitespace-nowrap font-normal">
      <span className={`size-2 rounded-full ${h.dot}`} aria-hidden />
      <span aria-hidden>{h.icon}</span> {h.label}
    </Badge>
  );
}
