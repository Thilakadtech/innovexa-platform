import { Badge } from "@/components/ui/badge";
import { levelClass } from "@/lib/overlap";

const LABEL: Record<string, string> = { duplicate: "Likely duplicate", overlapping: "Overlapping", related: "Related" };

export function LevelBadge({ level }: { level: string }) {
  return <Badge variant="outline" className={`text-[11px] ${levelClass[level] ?? ""}`}>{LABEL[level] ?? level}</Badge>;
}
