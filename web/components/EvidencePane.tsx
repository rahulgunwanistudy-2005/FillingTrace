"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { useReview } from "./ReviewContext";
import { StatusMark } from "./bits";
import { API, filingLabel, fmt, secTextFragmentUrl, shortHash, sourceFor } from "@/lib/format";

function EvidenceBody({ headingId }: { headingId: string }) {
  const { review, selected, fact, scenarioId } = useReview();
  const f = fact(selected);
  if (!review) return null;
  if (!f)
    return (
      <div className="ev-empty">
        <h2 id={headingId} className="ev-title">
          Source evidence
        </h2>
        <p>Select any underlined number to see the exact filing cell it came from, with accession, page and hash.</p>
        <p className="muted small">Every figure in this app is read from the SEC primary documents pinned in the source register.</p>
      </div>
    );
  const src = sourceFor(review, f.vintage);
  const checks = review.checks.filter((c) => c.inputs.includes(f.key));
  const evUrl = `${API}/api/evidence/${encodeURIComponent(f.key)}${scenarioId ? `?scenario=${encodeURIComponent(scenarioId)}` : ""}`;
  return (
    <div className="ev">
      <p className="ev-kicker">{scenarioId ? "Test data · mutated excerpt" : "Reported fact · as published"}</p>
      <h2 id={headingId} className="ev-title">
        {f.label} <span className="muted">· {f.period}</span>
      </h2>
      <p className="ev-value num">
        {f.status === "missing" ? "Missing in source" : f.status === "blank" ? "Blank cell" : f.raw_text || fmt(f.value)}
        <span className="ev-units"> USD millions</span>
      </p>
      <dl className="ev-dl">
        <dt>Filing</dt>
        <dd>
          {filingLabel(review, f.vintage)} · accession <span className="mono">{f.vintage}</span>
        </dd>
        <dt>Location</dt>
        <dd>
          Printed page {f.locator.printed_page} · “{f.locator.table_title}” · row “{f.locator.row_label}” · column “{f.locator.column_label}”
        </dd>
        <dt>Value status</dt>
        <dd>{f.status}</dd>
        <dt>Cell offset</dt>
        <dd className="mono">
          {f.locator.cell_char_start ?? "—"}–{f.locator.cell_char_end ?? "—"}
        </dd>
        <dt>Doc SHA-256</dt>
        <dd className="mono">{shortHash(src?.original_sha256 ?? "", 16)}</dd>
      </dl>
      <iframe
        className="ev-frame"
        title={`Captured filing excerpt with the ${f.label} ${f.period} cell highlighted`}
        src={evUrl}
        sandbox=""
        loading="lazy"
      />
      <div className="ev-actions">
        <Link className="btn btn-primary" href={`/evidence/?fact=${encodeURIComponent(f.key)}`}>
          Full evidence &amp; calculation
        </Link>
        <a className="btn" href={secTextFragmentUrl(f.locator.source_url, f.locator.scope_sentence)} target="_blank" rel="noopener noreferrer">
          Open on SEC.gov ↗
        </a>
      </div>
      {checks.length > 0 && (
        <div className="ev-checks">
          <h3>Controls using this value</h3>
          <ul>
            {checks.map((c) => (
              <li key={c.id}>
                <StatusMark status={c.status} /> <strong>{c.control}</strong> {c.period} · {c.formula}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function EvidencePane() {
  const { panelOpen, setPanelOpen, selected } = useReview();
  const dlg = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = dlg.current;
    if (!d) return;
    if (panelOpen && !d.open) d.showModal();
    if (!panelOpen && d.open) d.close();
  }, [panelOpen]);

  return (
    <>
      <aside className="evidence-pane" aria-labelledby="ev-heading-desktop" aria-live="polite">
        <EvidenceBody headingId="ev-heading-desktop" />
      </aside>
      <dialog ref={dlg} className="evidence-dialog" aria-labelledby="ev-heading-mobile" onClose={() => setPanelOpen(false)}>
        <div className="dialog-bar">
          <span className="muted small">Source evidence</span>
          <button type="button" className="btn" onClick={() => setPanelOpen(false)} autoFocus>
            Close
          </button>
        </div>
        {selected && <EvidenceBody headingId="ev-heading-mobile" />}
      </dialog>
    </>
  );
}
