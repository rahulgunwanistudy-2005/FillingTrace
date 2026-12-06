"use client";

import { Cite, ControlTag, Ready, StatusMark } from "@/components/bits";
import { useReview } from "@/components/ReviewContext";
import { filingLabel, signed, sourceFor } from "@/lib/format";
import type { Review } from "@/lib/types";

function TestMode() {
  const { scenarios, scenarioId, setScenario, review, loading } = useReview();
  return (
    <section className={`testmode ${scenarioId ? "is-on" : ""}`} aria-labelledby="tm-h">
      <h2 id="tm-h" className="section-h">
        Local test mode <span className="tm-flag">controlled mutation · not filing data</span>
      </h2>
      <p className="small">
        Each scenario edits an in-memory copy of a pinned excerpt, then reruns the same extractor and engine. The real excerpts, the read model and every export
        are untouched; exports are refused while a scenario is active.
      </p>
      <fieldset className="tm-options">
        <legend className="sr-only">Scenario</legend>
        <label className={!scenarioId ? "on" : ""}>
          <input type="radio" name="scenario" checked={!scenarioId} onChange={() => setScenario(null)} /> Off — true-source data
        </label>
        {scenarios.map((s) => (
          <label key={s.scenario_id} className={scenarioId === s.scenario_id ? "on" : ""}>
            <input type="radio" name="scenario" checked={scenarioId === s.scenario_id} onChange={() => setScenario(s.scenario_id)} /> {s.title}
          </label>
        ))}
      </fieldset>
      {loading && scenarioId && <p className="small muted">Running scenario…</p>}
      {review?.scenario && (
        <div className="tm-result" role="status">
          <p>{review.scenario.purpose}</p>
          <p>
            Expected to fire: {review.scenario.expected_failing_controls.length ? review.scenario.expected_failing_controls.join(", ") : "no failures (incomparable only)"} ·
            Observed failing: <strong>{review.scenario.observed_failing_controls.join(", ") || "none"}</strong> · Not passing:{" "}
            {review.scenario.observed_non_pass.join(", ") || "none"}
          </p>
        </div>
      )}
    </section>
  );
}

function Comparison({ r }: { r: Review }) {
  const comp = r.comparative;
  const orig = sourceFor(r, comp.original_vintage)!;
  const later = sourceFor(r, comp.comparative_vintage)!;
  const cv = r.checks.find((c) => c.control === "CV-1");
  const cross = r.checks.find((c) => c.id.endsWith(":cross"));
  return (
    <article>
      <p className="kicker">Comparative review · same period, two publication vintages</p>
      <h1 className="page-h">
        Does {comp.period} agree across the two filings?{" "}
        <span className="verdict">
          {comp.counts.match} of {comp.rows.length} lines match
        </span>
      </h1>
      <p className="lede small-lede">
        {comp.period} is first published as the current year in the {filingLabel(r, orig.accession)} and republished as the prior-year comparative in the{" "}
        {filingLabel(r, later.accession)}. Only rows with the same scope, period basis and units are compared; anything else is shown as incomparable, not
        converted. A difference prompts review of the later filing&apos;s explanation and does not by itself establish a restatement.
      </p>

      <div className="vintage-heads" aria-hidden="true">
        <div className="vh">
          <span className="vh-tag">Version A · original</span>
          <strong>{filingLabel(r, orig.accession)}</strong>
          <span className="mono small">{orig.accession}</span>
          <span className="small muted">filed {orig.filing_date}</span>
        </div>
        <div className="vh">
          <span className="vh-tag">Version B · comparative column</span>
          <strong>{filingLabel(r, later.accession)}</strong>
          <span className="mono small">{later.accession}</span>
          <span className="small muted">filed {later.filing_date}</span>
        </div>
      </div>

      <table className="data comp-table">
        <caption>
          {comp.period} nonaccrual loan activity, version A ({filingLabel(r, orig.accession)}, accession {orig.accession}) vs version B (
          {filingLabel(r, later.accession)}, accession {later.accession}). USD millions.
        </caption>
        <thead>
          <tr>
            <th scope="col">Line item</th>
            <th scope="col" className="r">
              A · {filingLabel(r, orig.accession)}
            </th>
            <th scope="col" className="r">
              B · {filingLabel(r, later.accession)}
            </th>
            <th scope="col" className="r">
              B − A
            </th>
            <th scope="col">Result</th>
          </tr>
        </thead>
        <tbody>
          {comp.rows.map((row) => (
            <tr key={row.measure} className={row.status === "break" ? "row-alert" : row.status !== "match" ? "row-warn" : undefined}>
              <th scope="row" className={row.measure.startsWith("reductions.") && row.measure !== "reductions.total" ? "indent" : undefined}>
                {row.label}
              </th>
              <td className="r">
                <Cite k={row.original?.key} />
              </td>
              <td className="r">
                <Cite k={row.comparative?.key} />
              </td>
              <td className={`r num ${row.status === "break" ? "var-fail" : ""}`}>{row.difference === null ? "—" : signed(row.difference)}</td>
              <td>
                <StatusMark status={row.status} />
                {row.reason && <div className="break-note">{row.reason}</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {cv && (
        <p className={`callout ${cv.status === "fail" ? "callout-fail" : ""}`}>
          <StatusMark status={cv.status} /> <ControlTag id="CV-1" /> {cv.formula}.{" "}
          {cv.status === "fail" && "Open each side's cell to check the filing text before concluding anything about a revision."}
        </p>
      )}
      {cross && (
        <p className="small">
          <StatusMark status={cross.status} /> <ControlTag id="CT-1" /> Cross-vintage continuity: {cross.message}. {cross.formula}.
        </p>
      )}
      <TestMode />
    </article>
  );
}

export default function Page() {
  return <Ready>{(r) => <Comparison r={r} />}</Ready>;
}
