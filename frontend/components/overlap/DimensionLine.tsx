// One line showing how two ideas compare on problem, solution, people affected and outcome.
import type { Dimensions } from "@/lib/overlap";
import { pct } from "@/lib/overlap";

const LABEL: Record<keyof Dimensions, string> = {
  problem: "Problem", solution: "Solution", users: "People affected", outcome: "Outcome",
};

export function DimensionLine({ dims }: { dims?: Dimensions | null }) {
  if (!dims) return null;
  const parts = (Object.keys(LABEL) as (keyof Dimensions)[]).map(k =>
    `${LABEL[k]} ${dims[k] === null || dims[k] === undefined ? "not stated" : pct(dims[k] as number)}`);
  return <p className="mt-1 text-xs text-muted-foreground">{parts.join(" · ")}</p>;
}
