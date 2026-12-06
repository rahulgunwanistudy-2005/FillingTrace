"use client";

import { useReview } from "./ReviewContext";
import { fmt, signed, spoken } from "@/lib/format";
import type { Review } from "@/lib/types";

/** A published number that opens its source cell. */
export function Cite({ k, show, className, signedDisplay }: { k: string | undefined | null; show?: string; className?: string; signedDisplay?: boolean }) {
  const { fact, select, selected } = useReview();
  const f = fact(k);
  if (!f) return <span className={`num ${className ?? ""}`}>{show ?? "—"}</span>;
  const text = show ?? (f.status === "missing" ? "missing" : f.status === "blank" ? "blank" : signedDisplay ? signed(f.value) : f.status === "dash" ? "—" : fmt(f.value));
  const isSel = selected === f.key;
  return (
    <button
      type="button"
      className={`cite num ${isSel ? "is-selected" : ""} ${f.status !== "reported" && f.status !== "zero" ? "is-" + f.status : ""} ${className ?? ""}`}
      aria-pressed={isSel}
      aria-label={`${spoken(f.value)}: ${f.label}, ${f.period}, ${f.vintage === "" ? "" : "Form 10-K page " + f.locator.printed_page}. Show source cell.`}
      onClick={() => select(f.key)}
      data-fact={f.key}
    >
      {text}
    </button>
  );
}

const STATUS_TEXT: Record<string, string> = {
  pass: "Pass",
  fail: "Fail",
  incomplete: "Incomplete",
  incomparable: "Incomparable",
  match: "Match",
  break: "Break",
  missing: "Missing",
  ok: "OK",
};
const GLYPH: Record<string, string> = { pass: "✓", match: "✓", fail: "✕", break: "✕", incomplete: "…", missing: "…", incomparable: "≠" };

export function StatusMark({ status, compact }: { status: string; compact?: boolean }) {
  return (
    <span className={`status status-${status}`}>
      <span aria-hidden="true">{GLYPH[status] ?? "•"}</span>
      {compact ? <span className="sr-only">{STATUS_TEXT[status] ?? status}</span> : <span>{STATUS_TEXT[status] ?? status}</span>}
    </span>
  );
}

export function Ready({ children }: { children: (r: Review) => React.ReactNode }) {
  const { review, loading, error, retry } = useReview();
  if (error && !review)
    return (
      <div className="state state-error" role="alert">
        <h2>The review data could not be loaded</h2>
        <p>{error}. The app only serves cached, pinned evidence; nothing is fetched from the SEC at request time.</p>
        <button type="button" className="btn" onClick={retry}>
          Try again
        </button>
      </div>
    );
  if (!review)
    return (
      <div className="state" aria-busy="true">
        <p className="muted">{loading ? "Loading the review from the read model…" : "No review available."}</p>
      </div>
    );
  return <>{children(review)}</>;
}

export function ControlTag({ id }: { id: string }) {
  const { review } = useReview();
  const name = review?.controls[id];
  return (
    <abbr className="control-tag" title={name}>
      {id}
    </abbr>
  );
}
