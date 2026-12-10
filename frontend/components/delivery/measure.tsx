"use client";
// Small shared pieces for impact measurement: status badges and the "baseline → target → reported → verified" line.
import { Badge } from "@/components/ui/badge";
import {
  ACHIEVEMENT_STAGES, BASELINE_LABEL, RESULT_STATUS, TARGET_LABEL, fmtNum, pct,
  type AchievementStage, type BaselineStatus, type PrimaryMetric, type ResultStatus, type TargetStatus,
} from "@/lib/delivery";

const small = "px-1.5 py-0 text-[10px] font-medium";

export function ResultBadge({ status }: { status: ResultStatus }) {
  const s = RESULT_STATUS[status] ?? RESULT_STATUS.no_result;
  return <Badge variant="outline" className={`${small} ${s.tone}`}>{s.label}</Badge>;
}

export function BaselineBadge({ status }: { status: BaselineStatus }) {
  const ok = status === "established" || status === "new_zero";
  const tone = ok ? "border-green-200 bg-green-50 text-success" : status === "unavailable" ? "border-rose-200 bg-rose-50 text-rose-700" : "border-amber-200 bg-amber-50 text-amber-800";
  return <Badge variant="outline" className={`${small} ${tone}`}>{BASELINE_LABEL[status] ?? status}</Badge>;
}

export function TargetBadge({ status }: { status: TargetStatus }) {
  const tone = status === "approved" ? "border-green-200 bg-green-50 text-success" : status === "provisional" ? "border-sky-200 bg-sky-50 text-sky-800" : "border-amber-200 bg-amber-50 text-amber-800";
  return <Badge variant="outline" className={`${small} ${tone}`}>{TARGET_LABEL[status] ?? status}</Badge>;
}

/** Innovation achievement progression: recognition alongside (never replacing) the lifecycle. */
export function StageTrack({ stage, compact = false }: { stage: AchievementStage | null; compact?: boolean }) {
  const order = Object.keys(ACHIEVEMENT_STAGES) as AchievementStage[];
  const at = stage ? order.indexOf(stage) : -1;
  if (compact) return <span className="text-xs">{stage ? ACHIEVEMENT_STAGES[stage] : <span className="text-muted-foreground">No stage confirmed</span>}</span>;
  return (
    <ol className="flex flex-wrap gap-1.5" aria-label="Innovation achievement stage">
      {order.map((s, n) => (
        <li key={s} aria-current={n === at ? "step" : undefined}
          className={`rounded-full border px-2.5 py-1 text-xs ${n <= at ? "border-navy bg-navy text-white" : "text-muted-foreground"}`}>
          {n + 1}. {ACHIEVEMENT_STAGES[s]}
        </li>
      ))}
    </ol>
  );
}

const unitOf = (u: string) => (u ? ` ${u}` : "");

/** Target as text: a value, or a range for "hit a value or range" metrics. */
export function targetText(p: { planned: number; target_max: number | null; unit: string }) {
  return p.target_max != null ? `${fmtNum(p.planned)}–${fmtNum(p.target_max)}${unitOf(p.unit)}` : `${fmtNum(p.planned)}${unitOf(p.unit)}`;
}

export function baselineText(p: { baseline: number | null; baseline_status: BaselineStatus; unit: string }) {
  if (p.baseline_status === "established" || p.baseline_status === "new_zero") return `${fmtNum(p.baseline)}${unitOf(p.unit)}`;
  return BASELINE_LABEL[p.baseline_status];
}

export function verifiedText(p: PrimaryMetric) {
  if (p.verified_actual == null) return null;
  const extra = p.verified_attainment_pct != null ? ` · ${pct(p.verified_attainment_pct)} of planned improvement`
    : p.verified_target_met != null ? (p.verified_target_met ? " · target met" : " · target not met") : "";
  return `${fmtNum(p.verified_actual)}${unitOf(p.unit)}${extra}`;
}
