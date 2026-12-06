"use client";

import Link from "next/link";
import { Cite, ControlTag, Ready, StatusMark } from "@/components/bits";
import { useReview } from "@/components/ReviewContext";
import { Waterfall } from "@/components/Waterfall";
import { filingLabel, fmt, shortHash, signed } from "@/lib/format";
import type { Review } from "@/lib/types";

function controlSummary(r: Review) {
  const by = new Map<string, { pass: number; total: number; worst: string }>();
  const rank: Record<string, number> = { pass: 0, incomplete: 1, incomparable: 2, fail: 3 };
  for (const c of r.checks) {
    const e = by.get(c.control) ?? { pass: 0, total: 0, worst: "pass" };
    e.total += 1;
    if (c.status === "pass") e.pass += 1;
    if (rank[c.status] > rank[e.worst]) e.worst = c.status;
    by.set(c.control, e);
  }
  return [...by.entries()].sort();
}

function Brief({ r }: { r: Review }) {
  const { select } = useReview();
  const h = r.headline;
  const rf = r.rollforwards.find((x) => x.vintage === h.vintage && x.period === h.to)!;
  const prev = r.rollforwards.find((x) => x.vintage === h.vintage && x.period === h.from)!;
  const ratio = Object.fromEntries(h.ratios.map((x) => [x.id, x]));
  const narrative = r.narratives.find((n) => n.vintage === h.vintage);
  const src25 = r.sources.find((s) => s.accession === h.vintage)!;
  const rising = h.closing.change > 0;
  const fail = r.checks.filter((c) => c.status !== "pass");

  return (
    <article className="brief">
      <p className="kicker">
        Scope · {r.facts[0] && "Consumer, excluding credit card, nonaccrual loans"} · USD millions · years ended December 31
      </p>
      <h1 className="headline">
        Nonaccrual loans {rising ? "rose" : "fell"} <Cite k={rf.net_change_reported?.key} show={fmt(Math.abs(h.closing.change))} /> to{" "}
        <Cite k={rf.closing_reported?.key} /> in {h.to} as additions climbed <span className="derived num" title="Derived: FY2025 additions less FY2024 additions">{signed(h.additions.delta)}</span>
      </h1>
      <p className="lede">
        Net flow swung <strong className="num">{signed(h.net_change.swing)}</strong>, from <Cite k={prev.net_change_reported?.key} /> in {h.from} to{" "}
        <Cite k={rf.net_change_reported?.key} />. Total reductions rose only <span className="num">{signed(h.reductions.delta)}</span>, so the higher inflow carried
        the balance up {ratio.closing_growth?.percent_display}.{" "}
        <span className="source-line">
          Source: {filingLabel(r, h.vintage)}, printed page {r.facts.find((f) => f.key === rf.closing_reported?.key)?.locator.printed_page}, accession{" "}
          <span className="mono">{h.vintage}</span>.
        </span>
      </p>

      {r.test_mode && fail.length > 0 && (
        <div className="callout callout-fail" role="alert">
          <strong>{fail.length} control{fail.length > 1 ? "s" : ""} not passing in this test scenario:</strong>{" "}
          {[...new Set(fail.map((c) => c.control))].join(", ")}. <Link href="/rollforward/">See them beside the values</Link>.
        </div>
      )}

      <section aria-labelledby="ledger-h" className="section">
        <h2 id="ledger-h" className="section-h">
          {h.to} roll-forward as published
        </h2>
        <dl className="ledger">
          <div>
            <dt>Opening</dt>
            <dd>
              <Cite k={rf.opening?.key} />
            </dd>
          </div>
          <div>
            <dt>Additions</dt>
            <dd>
              <Cite k={rf.additions?.key} />
            </dd>
          </div>
          <div>
            <dt>Total reductions</dt>
            <dd>
              <Cite k={rf.reductions_reported?.key} />
            </dd>
          </div>
          <div>
            <dt>Net change</dt>
            <dd>
              <Cite k={rf.net_change_reported?.key} signedDisplay />
            </dd>
          </div>
          <div className="ledger-total">
            <dt>Ending balance</dt>
            <dd>
              <Cite k={rf.closing_reported?.key} />
            </dd>
          </div>
        </dl>
        <Waterfall rf={rf} caption={`${h.to} movement from ${filingLabel(r, rf.vintage)}; bars are drawn from the parsed cell values.`} />
        <table className="data">
          <caption>
            Movement table: {h.to} vs {h.from}, both columns as published in the {filingLabel(r, h.vintage)} (USD millions)
          </caption>
          <thead>
            <tr>
              <th scope="col">Line</th>
              <th scope="col" className="r">
                {h.from}
              </th>
              <th scope="col" className="r">
                {h.to}
              </th>
              <th scope="col" className="r">
                Change
              </th>
              <th scope="col" className="r">
                Effect on net flow
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Beginning balance</th>
              <td className="r">
                <Cite k={prev.opening?.key} />
              </td>
              <td className="r">
                <Cite k={rf.opening?.key} />
              </td>
              <td className="r num">{signed((rf.opening?.value ?? 0) - (prev.opening?.value ?? 0))}</td>
              <td className="r muted">—</td>
            </tr>
            <tr>
              <th scope="row">Additions</th>
              <td className="r">
                <Cite k={prev.additions?.key} />
              </td>
              <td className="r">
                <Cite k={rf.additions?.key} />
              </td>
              <td className="r num">{signed(h.additions.delta)}</td>
              <td className="r num strong">{signed(h.additions.effect_on_net)}</td>
            </tr>
            {h.components.map((c) => (
              <tr key={c.measure}>
                <th scope="row" className="indent">
                  {c.label}
                </th>
                <td className="r">
                  <Cite k={c.keys[0]} />
                </td>
                <td className="r">
                  <Cite k={c.keys[1]} />
                </td>
                <td className="r num">{signed(c.delta)}</td>
                <td className="r num">{signed(c.effect_on_net)}</td>
              </tr>
            ))}
            <tr className="rule-top">
              <th scope="row">Total reductions</th>
              <td className="r">
                <Cite k={prev.reductions_reported?.key} />
              </td>
              <td className="r">
                <Cite k={rf.reductions_reported?.key} />
              </td>
              <td className="r num">{signed(h.reductions.delta)}</td>
              <td className="r num strong">{signed(h.reductions.effect_on_net)}</td>
            </tr>
            <tr>
              <th scope="row">Net changes</th>
              <td className="r">
                <Cite k={prev.net_change_reported?.key} />
              </td>
              <td className="r">
                <Cite k={rf.net_change_reported?.key} />
              </td>
              <td className="r num strong">{signed(h.net_change.swing)}</td>
              <td className="r num strong">{signed(h.additions.effect_on_net + h.reductions.effect_on_net)}</td>
            </tr>
            <tr className="rule-top">
              <th scope="row">Ending balance</th>
              <td className="r">
                <Cite k={prev.closing_reported?.key} />
              </td>
              <td className="r">
                <Cite k={rf.closing_reported?.key} />
              </td>
              <td className="r num strong">{signed(h.closing.change)}</td>
              <td className="r muted">—</td>
            </tr>
          </tbody>
        </table>
        <p className="small muted">
          Identity: {h.identity.formula} — <StatusMark status={h.identity.holds ? "pass" : "fail"} />. Reductions are published as positive magnitudes and
          subtracted once.
        </p>
      </section>

      <section aria-labelledby="layers-h" className="section layers">
        <h2 id="layers-h" className="section-h">
          What the filing says, what the arithmetic shows, what we infer
        </h2>
        <div className="layer">
          <h3>
            <span className="layer-tag">1</span> Reported fact
          </h3>
          <ul>
            {r.interpretation.reported.map((t) => (
              <li key={t}>{t}</li>
            ))}
            {narrative && (
              <li>
                Filing statement ({filingLabel(r, narrative.vintage)}, p. {narrative.printed_page}, residential real estate):{" "}
                <q className="quote">{narrative.statement}</q>
              </li>
            )}
          </ul>
        </div>
        <div className="layer">
          <h3>
            <span className="layer-tag">2</span> Arithmetic decomposition
          </h3>
          <ul>
            {r.interpretation.decomposition.map((t) => (
              <li key={t}>{t}</li>
            ))}
            <li>
              Ratios (exact fractions): ending balance change {ratio.closing_growth?.exact} = {ratio.closing_growth?.percent_display}; additions change{" "}
              {ratio.additions_growth?.exact} = {ratio.additions_growth?.percent_display}; reductions change {ratio.reductions_growth?.exact} ={" "}
              {ratio.reductions_growth?.percent_display}.
            </li>
          </ul>
        </div>
        <div className="layer layer-analyst">
          <h3>
            <span className="layer-tag">3</span> Analyst interpretation <span className="muted small">(reviewer-editable, not a source statement)</span>
          </h3>
          <ul>
            {r.interpretation.analyst.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
        <div className="layer layer-open">
          <h3>What this disclosure leaves unexplained</h3>
          <ul>
            {r.interpretation.open_questions.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
      </section>

      <section aria-labelledby="checks-h" className="section">
        <h2 id="checks-h" className="section-h">
          Check outcomes
        </h2>
        <table className="data compact">
          <caption className="sr-only">Controls and their outcomes across all periods and filings</caption>
          <thead>
            <tr>
              <th scope="col">Control</th>
              <th scope="col">What it tests</th>
              <th scope="col" className="r">
                Passing
              </th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            {controlSummary(r).map(([id, e]) => (
              <tr key={id} className={e.worst !== "pass" ? "row-alert" : undefined}>
                <th scope="row">
                  <ControlTag id={id} />
                </th>
                <td>{r.controls[id]}</td>
                <td className="r num">
                  {e.pass}/{e.total}
                </td>
                <td>
                  <StatusMark status={e.worst} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section aria-labelledby="vint-h" className="section">
        <h2 id="vint-h" className="section-h">
          Filing vintages in use
        </h2>
        <ul className="vintages">
          {r.sources.map((s) => (
            <li key={s.accession}>
              <strong>
                {s.form} for FY{s.fiscal_year}
              </strong>{" "}
              · accession <span className="mono">{s.accession}</span> · filed {s.filing_date} · {s.role} · printed page{" "}
              {r.facts.find((f) => f.vintage === s.accession && f.table === "consumer_nonaccrual_activity")?.locator.printed_page} ·{" "}
              <a href={s.url} target="_blank" rel="noopener noreferrer">
                SEC primary document ↗
              </a>{" "}
              · SHA-256 <span className="mono">{shortHash(s.original_sha256)}</span>
            </li>
          ))}
        </ul>
        <p className="small muted">
          Series basis: {r.series.map((s) => `${s.period} from ${filingLabel(r, s.vintage)} (${s.basis})`).join("; ")}.{" "}
          <button type="button" className="linklike" onClick={() => select(src25 && rf.closing_reported ? rf.closing_reported.key : null)}>
            Show the cited ending balance cell
          </button>
        </p>
      </section>
    </article>
  );
}

export default function Page() {
  return <Ready>{(r) => <Brief r={r} />}</Ready>;
}
