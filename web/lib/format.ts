import type { Review, SourceMeta } from "./types";

export const API = process.env.NEXT_PUBLIC_API_BASE ?? "";

const nf = new Intl.NumberFormat("en-US");

/** Accounting style: negatives in parentheses, as published. */
export function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return v < 0 ? `(${nf.format(Math.abs(v))})` : nf.format(v);
}

/** Explicit sign for changes and effects. Uses U+2212 minus. */
export function signed(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  if (v > 0) return `+${nf.format(v)}`;
  if (v < 0) return `−${nf.format(Math.abs(v))}`;
  return "0";
}

export function spoken(v: number | null | undefined): string {
  if (v === null || v === undefined) return "no value";
  return v < 0 ? `minus ${nf.format(Math.abs(v))}` : nf.format(v);
}

export function sourceFor(review: Review, accession: string): SourceMeta | undefined {
  return review.sources.find((s) => s.accession === accession);
}

export function filingLabel(review: Review, accession: string): string {
  const s = sourceFor(review, accession);
  return s ? `FY${s.fiscal_year} 10-K` : accession;
}

export function shortHash(h: string, n = 12): string {
  return h ? `${h.slice(0, n)}…` : "";
}

export const MEASURE_LABEL: Record<string, string> = {
  beginning_balance: "Beginning balance",
  additions: "Additions",
  "reductions.principal_payments_and_other": "Principal payments and other",
  "reductions.sales": "Sales",
  "reductions.charge_offs": "Charge-offs",
  "reductions.returned_to_performing": "Returned to performing status",
  "reductions.foreclosures_and_other_liquidations": "Foreclosures and other liquidations",
  "reductions.total": "Total reductions",
  net_change: "Net changes",
  ending_balance: "Ending balance",
};

export function secTextFragmentUrl(url: string, sentence: string): string {
  const words = sentence.replace(/\s+/g, " ").trim().split(" ").slice(0, 8).join(" ");
  return `${url}#:~:text=${encodeURIComponent(words)}`;
}
