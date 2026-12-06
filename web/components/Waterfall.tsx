"use client";

import { useReview } from "./ReviewContext";
import { fmt, signed } from "@/lib/format";
import type { Rollforward } from "@/lib/types";

const SHORT: Record<string, string[]> = {
  opening: ["Opening", "balance"],
  additions: ["Additions"],
  "reductions.principal_payments_and_other": ["Principal pay-", "ments & other"],
  "reductions.sales": ["Sales"],
  "reductions.charge_offs": ["Charge-offs"],
  "reductions.returned_to_performing": ["Returned to", "performing"],
  "reductions.foreclosures_and_other_liquidations": ["Foreclosures &", "liquidations"],
  closing: ["Ending", "balance"],
};

interface Bar {
  id: string;
  key?: string;
  kind: "total" | "up" | "down";
  from: number;
  to: number;
  value: number;
  label: string[];
}

/** Waterfall drawn from parsed values. Decorative for assistive tech; the adjacent table is the accessible equivalent. */
export function Waterfall({ rf, caption }: { rf: Rollforward; caption: string }) {
  const { select, selected } = useReview();
  const bars: Bar[] = [];
  const opening = rf.opening?.value ?? 0;
  bars.push({ id: "opening", key: rf.opening?.key, kind: "total", from: 0, to: opening, value: opening, label: SHORT.opening });
  let run = opening;
  const add = rf.additions?.value ?? 0;
  bars.push({ id: "additions", key: rf.additions?.key, kind: "up", from: run, to: run + add, value: add, label: SHORT.additions });
  run += add;
  for (const c of rf.components) {
    const v = c.value ?? 0;
    bars.push({ id: c.measure, key: c.key, kind: "down", from: run, to: run - v, value: -v, label: SHORT[c.measure] ?? [c.label] });
    run -= v;
  }
  const closing = rf.closing_reported?.value ?? 0;
  bars.push({ id: "closing", key: rf.closing_reported?.key, kind: "total", from: 0, to: closing, value: closing, label: SHORT.closing });
  const recomputedClose = run;

  const W = 760;
  const H = 300;
  const padL = 8;
  const padR = 8;
  const top = 26;
  const base = 230;
  const peak = Math.max(...bars.map((b) => Math.max(b.from, b.to))) * 1.06;
  const y = (v: number) => base - (v / peak) * (base - top);
  const slot = (W - padL - padR) / bars.length;
  const bw = Math.min(56, slot * 0.62);

  return (
    <figure className="waterfall">
      <svg viewBox={`0 0 ${W} ${H}`} aria-hidden="true" focusable="false" className="wf-svg">
        <line x1={padL} x2={W - padR} y1={base} y2={base} className="wf-axis" />
        {bars.map((b, i) => {
          const cx = padL + slot * i + slot / 2;
          const y0 = y(Math.max(b.from, b.to));
          const y1 = y(Math.min(b.from, b.to));
          const next = bars[i + 1];
          const isSel = b.key && selected === b.key;
          return (
            <g key={b.id} className={`wf-bar wf-${b.kind} ${isSel ? "is-selected" : ""}`} onClick={() => b.key && select(b.key)}>
              <rect x={cx - bw / 2} y={y0} width={bw} height={Math.max(1, y1 - y0)} rx={1.5} />
              {next && next.kind !== "total" && (
                <line x1={cx + bw / 2} x2={cx + slot - bw / 2} y1={y(b.kind === "total" ? b.to : b.to)} y2={y(b.kind === "total" ? b.to : b.to)} className="wf-link" />
              )}
              <text x={cx} y={b.kind === "down" ? y1 + 13 : y0 - 7} className="wf-val" textAnchor="middle">
                {b.kind === "total" ? fmt(b.value) : signed(b.value)}
              </text>
              {b.label.map((ln, j) => (
                <text key={j} x={cx} y={base + 17 + j * 13} className="wf-lab" textAnchor="middle">
                  {ln}
                </text>
              ))}
            </g>
          );
        })}
      </svg>
      <figcaption className="small muted">
        {caption} Running total from the detailed lines reaches {fmt(recomputedClose)}
        {recomputedClose === closing ? ", equal to the published ending balance." : `, against a published ending balance of ${fmt(closing)}.`}
      </figcaption>
    </figure>
  );
}
