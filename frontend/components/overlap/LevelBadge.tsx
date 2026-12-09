import { Badge } from "@/components/ui/badge";
import { levelClass } from "@/lib/overlap";

export function LevelBadge({ level }: { level: string }) {
  return <Badge variant="outline" className={`uppercase tracking-wide text-[10px] ${levelClass[level] ?? ""}`}>{level}</Badge>;
}
