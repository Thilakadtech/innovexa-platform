"use client";
// Lightweight SVG charts (no chart dependency). One series in blue; planned target dashed.
import { useState } from "react";
import type { Initiative, Metric } from "@/lib/delivery";
import { fmtDate, pct } from "@/lib/delivery";

const SERIES = "#257de0";

type Tip = { x: number; y: number; content: React.ReactNode } | null;
function Tooltip({ tip }: { tip: Tip }) {
  if (!tip) return null;
  return (
    <div className="pointer-events-none fixed z-50 rounded-md border bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-md"
      style={{ left: tip.x + 14, top: tip.y + 14 }}>
      {tip.content}
    </div>
  );
}

export function RealisationChart({ items, onSelect }: { items: Initiative[]; onSelect?: (id: number) => void }) {
  const [tip, setTip] = useState<Tip>(null);
  const W = 560, rowH = 34, left = 210, right = 50, H = items.length * rowH + 24, max = 120;
  const x = (v: number) => left + (Math.max(0, Math.min(v, max)) / max) * (W - left - right);
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Verified target attainment of each initiative's primary metric">
        {[0, 50, 100].map((g) => (
          <g key={g}>
            <line x1={x(g)} x2={x(g)} y1={0} y2={H - 18} className="stroke-border" strokeDasharray={g === 100 ? "4 3" : undefined} />
            <text x={x(g)} y={H - 4} fontSize={11} textAnchor="middle" className="fill-muted-foreground">{g}%</text>
          </g>
        ))}
        {items.map((i, k) => {
          const y = k * rowH + 8, v = i.avg_verified_attainment_pct ?? 0;
          const label = i.title.length > 32 ? i.title.slice(0, 31) + "…" : i.title;
          return (
            <g key={i.id} className="cursor-pointer" onClick={() => onSelect?.(i.id)}
              onMouseMove={(e) => setTip({ x: e.clientX, y: e.clientY, content: (
                <div><div className="font-medium">{i.title}</div>
                  {i.primary_metric ? <>
                    <div>Primary metric: {i.primary_metric.name}</div>
                    <div>Verified {i.primary_metric.verified_actual ?? "–"}, target {i.primary_metric.planned} {i.primary_metric.unit} ({pct(i.primary_metric.verified_attainment_pct)})</div>
                    <div className="mt-1 max-w-72 text-muted-foreground">{i.primary_metric.attainment_note ?? i.primary_metric.attainment_basis}</div>
                  </> : <div>No metric defined yet</div>}
                </div>) })}
              onMouseLeave={() => setTip(null)}>
              <rect x={0} y={y - 4} width={W} height={rowH} fill="transparent" />
              <text x={left - 10} y={y + 13} fontSize={12} textAnchor="end" className="fill-foreground">{label}</text>
              <rect x={left} y={y + 3} width={Math.max(0, x(v) - left)} height={14} rx={4} fill={SERIES} />
              <text x={x(v) + 6} y={y + 14} fontSize={12} className="fill-foreground">{i.avg_verified_attainment_pct == null ? (i.primary_metric?.verified_actual != null ? "verified, no % (see basis)" : "not verified yet") : pct(i.avg_verified_attainment_pct)}</text>
            </g>
          );
        })}
      </svg>
      <Tooltip tip={tip} />
    </>
  );
}

export function MetricChart({ m }: { m: Metric }) {
  const [tip, setTip] = useState<Tip>(null);
  const W = 260, H = 110, pad = { l: 8, r: 8, t: 12, b: 18 };
  const pts = m.measurements;
  const vals = [...(m.baseline == null ? [] : [m.baseline]), m.planned, ...pts.map((p) => p.value)];
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (lo === hi) { lo -= 1; hi += 1; }
  const span = hi - lo; lo -= span * 0.08; hi += span * 0.08;
  const y = (v: number) => pad.t + ((hi - v) / (hi - lo)) * (H - pad.t - pad.b);
  const times = pts.map((p) => +new Date(p.on));
  const t0 = Math.min(...times), t1 = Math.max(...times);
  const x = (t: number) => (pts.length < 2 ? W / 2 : pad.l + ((t - t0) / (t1 - t0)) * (W - pad.l - pad.r));
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`${m.name} over time`}>
        <line x1={pad.l} x2={W - pad.r} y1={y(m.planned)} y2={y(m.planned)} className="stroke-muted-foreground" strokeDasharray="4 3" />
        <text x={W - pad.r} y={y(m.planned) - 4} fontSize={10} textAnchor="end" className="fill-muted-foreground">planned {m.planned}</text>
        {m.baseline != null && <>
          <line x1={pad.l} x2={W - pad.r} y1={y(m.baseline)} y2={y(m.baseline)} className="stroke-border" />
          <text x={W - pad.r} y={y(m.baseline) + 12} fontSize={10} textAnchor="end" className="fill-muted-foreground">baseline {m.baseline}</text>
        </>}
        {pts.length ? (
          <>
            <polyline fill="none" stroke={SERIES} strokeWidth={2} points={pts.map((p) => `${x(+new Date(p.on))},${y(p.value)}`).join(" ")} />
            {pts.map((p) => (
              <g key={p.id} onMouseMove={(e) => setTip({ x: e.clientX, y: e.clientY, content: <span>{p.period || fmtDate(p.on)}: <b>{p.value} {m.unit}</b> · {p.verification}{p.note ? ` · ${p.note}` : ""}</span> })}
                onMouseLeave={() => setTip(null)}>
                <circle cx={x(+new Date(p.on))} cy={y(p.value)} r={4} fill={p.verification === "verified" ? SERIES : "white"} stroke={SERIES} strokeWidth={2} />
                <circle cx={x(+new Date(p.on))} cy={y(p.value)} r={12} fill="transparent" />
              </g>
            ))}
            <text x={pad.l} y={H - 4} fontSize={10} className="fill-muted-foreground">{fmtDate(pts[0].on)}</text>
            <text x={W - pad.r} y={H - 4} fontSize={10} textAnchor="end" className="fill-muted-foreground">{fmtDate(pts[pts.length - 1].on)}</text>
          </>
        ) : (
          <text x={W / 2} y={H / 2} fontSize={11} textAnchor="middle" className="fill-muted-foreground">No measurements yet</text>
        )}
      </svg>
      <div className="mt-1 flex gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1"><span className="inline-block w-3.5 border-t-2" style={{ borderColor: SERIES }} />Actual (filled = verified)</span>
        <span className="flex items-center gap-1"><span className="inline-block w-3.5 border-t-2 border-dashed border-muted-foreground" />Planned</span>
      </div>
      <Tooltip tip={tip} />
    </div>
  );
}
