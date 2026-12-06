"use client";

import { useEffect, useState } from "react";
import { Cite, ControlTag, Ready, StatusMark } from "@/components/bits";
import { useReview } from "@/components/ReviewContext";
import { API, filingLabel, fmt, secTextFragmentUrl, shortHash, sourceFor } from "@/lib/format";
import type { Review } from "@/lib/types";

const EXPORTS = [
  { name: "tieout.xlsx", title: "Excel tie-out workbook", desc: "Reported constants with live formulas for every recomputation, variance and status; comparative and driver sheets; source URLs." },
  { name: "facts.csv", title: "Normalized facts (CSV)", desc: "One row per fact: key, value, status, raw text, accession, row/column labels, cell offsets, page, hashes." },
  { name: "manifest.json", title: "Manifest", desc: "Sources, hashes, facts with locators, every check with its inputs, derived values and the digest definition." },
  { name: "memo.pdf", title: "One-page analyst memo (PDF)", desc: "Periods, scope, quantitative drivers, check outcomes and what needs further evidence." },
];

interface Run {
  id: number;
  started_at: string;
  mode: string;
  status: string;
  digest: string | null;
  unchanged: number;
  error_code: string | null;
  seconds: number | null;
}

function Evidence({ r }: { r: Review }) {
  const { selected, fact, select, scenarioId } = useReview();
  const [runs, setRuns] = useState<Run[]>([]);
  useEffect(() => {
    fetch(`${API}/api/runs`, { cache: "no-store" })
      .then((x) => (x.ok ? x.json() : { runs: [] }))
      .then((j) => setRuns(j.runs ?? []))
      .catch(() => setRuns([]));
  }, []);
  const f = fact(selected);
  const src = f ? sourceFor(r, f.vintage) : undefined;
  const checks = f ? r.checks.filter((c) => c.inputs.includes(f.key)) : [];
  const defaultKey = r.rollforwards.find((x) => x.vintage === r.headline.vintage && x.period === r.headline.to)?.closing_reported?.key;

  return (
    <article>
      <p className="kicker">Evidence &amp; exports</p>
      <h1 className="page-h">Where did the number come from?</h1>

      <section className="section" aria-labelledby="sel-h">
        <h2 id="sel-h" className="section-h">
          Selected output
        </h2>
        {!f ? (
          <div className="state">
            <p>No value selected. Pick any number in the app, or start with the FY2025 ending balance.</p>
            <button type="button" className="btn btn-primary" onClick={() => select(defaultKey ?? null)}>
              Show FY2025 ending balance
            </button>
          </div>
        ) : (
          <div className="evidence-grid">
            <dl className="kv">
              <dt>Fact key</dt>
              <dd className="mono wrap">{f.key}</dd>
              <dt>Value</dt>
              <dd>
                <span className="num strong">{f.raw_text || "—"}</span> → stored as <span className="num">{f.value ?? "null"}</span> ({f.status}, {f.units})
              </dd>
              <dt>Period</dt>
              <dd>
                {f.period} ({f.period_start ?? "instant"} to {f.period_end})
              </dd>
              <dt>Accession</dt>
              <dd className="mono">{f.vintage}</dd>
              <dt>Filing</dt>
              <dd>
                {filingLabel(r, f.vintage)}, filed {src?.filing_date}, {src?.primary_document}
              </dd>
              <dt>Source URL</dt>
              <dd className="wrap">
                <a href={f.locator.source_url} target="_blank" rel="noopener noreferrer">
                  {f.locator.source_url}
                </a>
              </dd>
              <dt>Table title</dt>
              <dd>{f.locator.table_title}</dd>
              <dt>Section locator</dt>
              <dd>
                MD&amp;A · Consumer Credit Portfolio · “{f.locator.section_heading}” · printed page {f.locator.printed_page} (“{f.locator.page_footer}”)
              </dd>
              <dt>Scope sentence</dt>
              <dd>
                <q>{f.locator.scope_sentence}</q>
              </dd>
              <dt>Row / column</dt>
              <dd>
                row {f.locator.row_index} “{f.locator.row_label}” · column {f.locator.column_index} “{f.locator.column_label}”
              </dd>
              <dt>Cell offsets</dt>
              <dd className="mono">
                {f.locator.cell_char_start}–{f.locator.cell_char_end} in {f.locator.document} (table starts at {f.locator.table_char_start})
              </dd>
              <dt>Document SHA-256</dt>
              <dd className="mono wrap">{src?.original_sha256}</dd>
              <dt>Captured excerpt</dt>
              <dd>
                bytes {src?.excerpt_range[0]}–{src?.excerpt_range[1]} · SHA-256 <span className="mono">{shortHash(src?.excerpt_sha256 ?? "", 16)}</span> ·{" "}
                {src?.capture_method}
              </dd>
              <dt>Publisher PDF</dt>
              <dd>
                printed page {src?.publisher_pdf.printed_page} = PDF page {src?.publisher_pdf.pdf_page_index}; {src?.publisher_pdf.crosscheck}
              </dd>
            </dl>
            <div>
              <iframe
                className="ev-frame ev-frame-lg"
                title={`Captured excerpt of ${filingLabel(r, f.vintage)} with the ${f.label} ${f.period} cell highlighted`}
                src={`${API}/api/evidence/${encodeURIComponent(f.key)}${scenarioId ? `?scenario=${encodeURIComponent(scenarioId)}` : ""}`}
                sandbox=""
              />
              <p className="small">
                <a href={secTextFragmentUrl(f.locator.source_url, f.locator.scope_sentence)} target="_blank" rel="noopener noreferrer">
                  Open the filing at this table on SEC.gov ↗
                </a>{" "}
                ·{" "}
                <a href={`${API}/api/sources/${src?.source_id}/excerpt`} download>
                  Download captured excerpt
                </a>
              </p>
            </div>
          </div>
        )}
        {f && (
          <div className="calc">
            <h3 className="sub-h">Calculations that use this value</h3>
            {checks.length === 0 ? (
              <p className="small muted">No control uses this value.</p>
            ) : (
              <table className="data compact">
                <caption className="sr-only">Controls whose inputs include the selected fact</caption>
                <thead>
                  <tr>
                    <th scope="col">Control</th>
                    <th scope="col">Period · filing</th>
                    <th scope="col">Calculation</th>
                    <th scope="col">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {checks.map((c) => (
                    <tr key={c.id} className={c.status !== "pass" ? "row-alert" : undefined}>
                      <th scope="row">
                        <ControlTag id={c.control} />
                      </th>
                      <td>
                        {c.period} · {c.vintage ? filingLabel(r, c.vintage) : ""}
                      </td>
                      <td>
                        <div className="formula num">{c.formula}</div>
                        <div className="small muted">
                          inputs:{" "}
                          {c.inputs.slice(0, 12).map((k, i) => (
                            <span key={k}>
                              {i > 0 && " · "}
                              <Cite k={k} show={`${fact(k)?.label ?? k} ${fact(k)?.period ?? ""} ${fmt(fact(k)?.value)}`} className="cite-inline" />
                            </span>
                          ))}
                        </div>
                      </td>
                      <td>
                        <StatusMark status={c.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </section>

      <section className="section" aria-labelledby="exp-h">
        <h2 id="exp-h" className="section-h">
          Exports
        </h2>
        {r.test_mode ? (
          <p className="callout callout-fail" role="alert">
            Exports are disabled in test mode. They are generated only from true-source data; exit test mode to download.
          </p>
        ) : (
          <ul className="exports">
            {EXPORTS.map((e) => (
              <li key={e.name}>
                <a className="btn btn-primary" href={`${API}/api/exports/${e.name}`} download data-export={e.name}>
                  Download {e.title}
                </a>
                <span className="small muted">{e.desc}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="small muted">
          Every export carries review digest <span className="mono wrap">{r.digest}</span>. Reproduce with <code>filingtrace verify</code>.
        </p>
      </section>

      <section className="section" aria-labelledby="reg-h">
        <h2 id="reg-h" className="section-h">
          Source register
        </h2>
        <table className="data compact">
          <caption className="sr-only">Pinned sources</caption>
          <thead>
            <tr>
              <th scope="col">Filing</th>
              <th scope="col">Accession</th>
              <th scope="col">Primary document SHA-256</th>
              <th scope="col">Shipped excerpt</th>
            </tr>
          </thead>
          <tbody>
            {r.sources.map((s) => (
              <tr key={s.accession}>
                <th scope="row">
                  <a href={s.index_url} target="_blank" rel="noopener noreferrer">
                    {s.form} FY{s.fiscal_year}
                  </a>{" "}
                  <span className="small muted">filed {s.filing_date}</span>
                </th>
                <td className="mono">{s.accession}</td>
                <td className="mono wrap small">{s.original_sha256}</td>
                <td className="small">
                  bytes {s.excerpt_range[0].toLocaleString()}–{s.excerpt_range[1].toLocaleString()} of {s.original_bytes.toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="small muted">
          Facts are read from the SEC HTML primary documents. The publisher PDFs are used only to confirm printed pages and cross-check values. The public app never
          fetches remote content; it serves the pinned evidence above.
        </p>
      </section>

      {runs.length > 0 && (
        <section className="section" aria-labelledby="runs-h">
          <h2 id="runs-h" className="section-h">
            Ingest log (this server)
          </h2>
          <table className="data compact">
            <caption className="sr-only">Recent ingest runs</caption>
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Started (UTC)</th>
                <th scope="col">Route</th>
                <th scope="col">Result</th>
                <th scope="col">Digest</th>
              </tr>
            </thead>
            <tbody>
              {runs.slice(0, 6).map((x) => (
                <tr key={x.id}>
                  <td className="num">{x.id}</td>
                  <td className="num">{x.started_at}</td>
                  <td>{x.mode}</td>
                  <td>
                    {x.status}
                    {x.unchanged ? " (unchanged)" : ""}
                    {x.error_code ? ` · ${x.error_code}` : ""}
                  </td>
                  <td className="mono">{x.digest ? shortHash(x.digest, 12) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </article>
  );
}

export default function Page() {
  return <Ready>{(r) => <Evidence r={r} />}</Ready>;
}
