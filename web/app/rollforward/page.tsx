"use client";

import { useMemo, useState } from "react";
import { Cite, ControlTag, Ready, StatusMark } from "@/components/bits";
import { filingLabel, fmt, signed } from "@/lib/format";
import type { Check, Review, Rollforward } from "@/lib/types";

function checkFor(r: Review, rf: Rollforward, control: string): Check | undefined {
  return r.checks.find((c) => c.control === control && c.period === rf.period && c.vintage === rf.vintage);
}

function Variance({ c }: { c?: Check }) {
  if (!c) return <td className="r muted">—</td>;
  return (
    <td className={`r num ${c.status === "fail" ? "var-fail" : ""}`}>
      {c.variance === null ? "n/a" : signed(c.variance)}
    </td>
  );
}

function CheckCell({ c }: { c?: Check }) {
  if (!c) return <td />;
  return (
    <td>
      <StatusMark status={c.status} /> <ControlTag id={c.control} />
      {c.status === "fail" && (
        <div className="break-note" role="note">
          Recomputed {fmt(c.computed)} vs published {fmt(c.expected)}
        </div>
      )}
    </td>
  );
}

function SelectedYear({ r, rf }: { r: Review; rf: Rollforward }) {
  const rf1 = checkFor(r, rf, "RF-1");
  const rf2 = checkFor(r, rf, "RF-2");
  const rf3 = checkFor(r, rf, "RF-3");
  const others = r.checks.filter((c) => c.period === rf.period && c.vintage === rf.vintage && !["RF-1", "RF-2", "RF-3"].includes(c.control));
  const total = rf.reductions_reported?.value ?? 0;
  const maxComp = Math.max(...rf.components.map((c) => c.value ?? 0), 1);
  const fy = rf.period.slice(2);
  const comps = r.composition.filter((c) => c.vintage === rf.vintage && (c.date.startsWith(fy) || c.date.startsWith(String(Number(fy) - 1))));

  return (
    <>
      <table className="data rf-table">
        <caption>
          {rf.period} as published in the {filingLabel(r, rf.vintage)} (accession <span className="mono">{rf.vintage}</span>) alongside the independent
          recomputation. USD millions.
        </caption>
        <thead>
          <tr>
            <th scope="col">Line item</th>
            <th scope="col" className="r">
              Published
            </th>
            <th scope="col" className="r">
              Recomputed
            </th>
            <th scope="col" className="r">
              Variance
            </th>
            <th scope="col">Check</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Beginning balance</th>
            <td className="r">
              <Cite k={rf.opening?.key} />
            </td>
            <td className="r muted">input</td>
            <td className="r muted">—</td>
            <td />
          </tr>
          <tr>
            <th scope="row">Additions</th>
            <td className="r">
              <Cite k={rf.additions?.key} />
            </td>
            <td className="r num muted">+{fmt(rf.additions?.value ?? null)}</td>
            <td className="r muted">—</td>
            <td />
          </tr>
          <tr className="group-row">
            <th scope="row" colSpan={5}>
              Reductions (published as positive magnitudes; subtracted once)
            </th>
          </tr>
          {rf.components.map((c) => (
            <tr key={c.measure}>
              <th scope="row" className="indent">
                {c.label}
              </th>
              <td className="r">
                <Cite k={c.key} />
              </td>
              <td className="r num muted">{c.contribution === null ? "n/a" : signed(c.contribution)}</td>
              <td className="r muted">—</td>
              <td />
            </tr>
          ))}
          <tr className={`rule-top ${rf1?.status === "fail" ? "row-alert" : ""}`}>
            <th scope="row">Total reductions</th>
            <td className="r">
              <Cite k={rf.reductions_reported?.key} />
            </td>
            <td className="r num">{fmt(rf.recomputed.reductions)}</td>
            <Variance c={rf1} />
            <CheckCell c={rf1} />
          </tr>
          <tr className={rf2?.status === "fail" ? "row-alert" : ""}>
            <th scope="row">Net changes</th>
            <td className="r">
              <Cite k={rf.net_change_reported?.key} />
            </td>
            <td className="r num">{signed(rf.recomputed.net_change)}</td>
            <Variance c={rf2} />
            <CheckCell c={rf2} />
          </tr>
          <tr className={`rule-top strong-row ${rf3?.status === "fail" ? "row-alert" : ""}`}>
            <th scope="row">Ending balance</th>
            <td className="r">
              <Cite k={rf.closing_reported?.key} />
            </td>
            <td className="r num">{fmt(rf.recomputed.closing)}</td>
            <Variance c={rf3} />
            <CheckCell c={rf3} />
          </tr>
        </tbody>
      </table>

      <section className="section" aria-labelledby="col-checks">
        <h2 id="col-checks" className="section-h">
          Controls on this column
        </h2>
        <ul className="check-list">
          {[rf1, rf2, rf3, ...others].filter(Boolean).map((c) => (
            <li key={c!.id} className={c!.status !== "pass" ? "is-alert" : ""}>
              <StatusMark status={c!.status} /> <ControlTag id={c!.control} /> <span className="check-name">{c!.name}</span>
              <div className="formula num">{c!.formula}</div>
              {c!.message && <div className="small muted">{c!.message}</div>}
            </li>
          ))}
        </ul>
      </section>

      <section className="section" aria-labelledby="cat-h">
        <h2 id="cat-h" className="section-h">
          Category breakdown
        </h2>
        <div className="two-col">
          <div>
            <h3 className="sub-h">Reductions by type, {rf.period}</h3>
            <table className="data bars">
              <caption className="sr-only">Reduction components with share of total reductions</caption>
              <thead>
                <tr>
                  <th scope="col">Type</th>
                  <th scope="col" className="r">
                    USD m
                  </th>
                  <th scope="col" className="r">
                    Share
                  </th>
                  <th scope="col" aria-hidden="true" className="bar-col" />
                </tr>
              </thead>
              <tbody>
                {rf.components.map((c) => (
                  <tr key={c.measure}>
                    <th scope="row">{c.label}</th>
                    <td className="r">
                      <Cite k={c.key} />
                    </td>
                    <td className="r num">{total && c.value !== null ? `${((100 * c.value) / total).toFixed(1)}%` : "—"}</td>
                    <td aria-hidden="true" className="bar-col">
                      <span className="hbar" style={{ width: `${(100 * (c.value ?? 0)) / maxComp}%` }} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div>
            <h3 className="sub-h">Balance by product at year-end (nonperforming assets table)</h3>
            <table className="data">
              <caption className="sr-only">Nonaccrual loans by product at year-end, same filing</caption>
              <thead>
                <tr>
                  <th scope="col">Product</th>
                  {comps.map((c) => (
                    <th key={c.date} scope="col" className="r">
                      {c.date}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Residential real estate</th>
                  {comps.map((c) => (
                    <td key={c.date} className="r">
                      <Cite k={c.residential_real_estate?.key} />
                    </td>
                  ))}
                </tr>
                <tr>
                  <th scope="row">Auto and other</th>
                  {comps.map((c) => (
                    <td key={c.date} className="r">
                      <Cite k={c.auto_and_other?.key} />
                    </td>
                  ))}
                </tr>
                <tr className="rule-top">
                  <th scope="row">Total nonaccrual loans</th>
                  {comps.map((c) => (
                    <td key={c.date} className="r">
                      <Cite k={c.total?.key} />
                    </td>
                  ))}
                </tr>
                <tr>
                  <th scope="row" className="muted">
                    Residential share
                  </th>
                  {comps.map((c) => (
                    <td key={c.date} className="r num muted">
                      {c.residential_share?.percent_display ?? "—"}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
            <p className="small muted">
              Flows are not split by product in the activity table; composition is only disclosed at year-ends. Totals tie to the roll-forward endpoints (
              <ControlTag id="XT-1" />, <ControlTag id="XT-2" />
              ).
            </p>
          </div>
        </div>
      </section>
    </>
  );
}

function YearOverYear({ r, pair }: { r: Review; pair: string }) {
  const d = r.drivers.find((x) => `${x.vintage}|${x.to}` === pair) ?? r.headline;
  const a = r.rollforwards.find((x) => x.vintage === d.vintage && x.period === d.from)!;
  const b = r.rollforwards.find((x) => x.vintage === d.vintage && x.period === d.to)!;
  if (!d || d.status !== "ok")
    return (
      <p className="state" role="status">
        Year-over-year decomposition is unavailable because an input line is missing or blank.
      </p>
    );
  return (
    <>
      <table className="data">
        <caption>
          {d.to} vs {d.from}, both columns from the {filingLabel(r, d.vintage)}. USD millions.
        </caption>
        <thead>
          <tr>
            <th scope="col">Line</th>
            <th scope="col" className="r">
              {d.from}
            </th>
            <th scope="col" className="r">
              {d.to}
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
            <th scope="row">Additions</th>
            <td className="r">
              <Cite k={a.additions?.key} />
            </td>
            <td className="r">
              <Cite k={b.additions?.key} />
            </td>
            <td className="r num">{signed(d.additions.delta)}</td>
            <td className="r num strong">{signed(d.additions.effect_on_net)}</td>
          </tr>
          {d.components.map((c) => (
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
          <tr className="rule-top strong-row">
            <th scope="row">Net-flow swing</th>
            <td className="r num">{signed(d.net_change.from)}</td>
            <td className="r num">{signed(d.net_change.to)}</td>
            <td className="r num">{signed(d.net_change.swing)}</td>
            <td className="r num">{signed(d.additions.effect_on_net + d.reductions.effect_on_net)}</td>
          </tr>
          <tr>
            <th scope="row">Ending balance</th>
            <td className="r">
              <Cite k={a.closing_reported?.key} />
            </td>
            <td className="r">
              <Cite k={b.closing_reported?.key} />
            </td>
            <td className="r num">{signed(d.closing.change)}</td>
            <td className="r muted">—</td>
          </tr>
        </tbody>
      </table>
      <p className="small">
        {d.identity.formula} <StatusMark status={d.identity.holds ? "pass" : "fail"} />
      </p>
      <ul className="ratio-list small">
        {d.ratios.map((x) => (
          <li key={x.id}>
            {x.label}: <span className="num">{x.exact}</span> = <span className="num">{x.percent_display}</span>{" "}
            <span className="muted">(exact decimal {x.decimal})</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function RollforwardView({ r }: { r: Review }) {
  const [mode, setMode] = useState<"year" | "yoy">("year");
  const periods = useMemo(() => [...new Set(r.rollforwards.map((x) => x.period))].sort().reverse(), [r]);
  const [period, setPeriod] = useState(periods[0]);
  const vintagesFor = r.rollforwards.filter((x) => x.period === period);
  const [vintagePick, setVintagePick] = useState<string | null>(null);
  const rf = vintagesFor.find((x) => x.vintage === vintagePick) ?? vintagesFor.find((x) => r.series.find((s) => s.period === period)?.vintage === x.vintage) ?? vintagesFor[0];
  const pairs = r.drivers.filter((d) => d.status === "ok");
  const [pair, setPair] = useState(`${r.headline.vintage}|${r.headline.to}`);

  return (
    <article>
      <p className="kicker">Roll-forward · published vs recomputed</p>
      <h1 className="page-h">Does the table add up?</h1>
      <div className="toolbar" role="group" aria-label="Roll-forward view options">
        <fieldset className="seg">
          <legend className="sr-only">View</legend>
          <label className={mode === "year" ? "on" : ""}>
            <input type="radio" name="mode" checked={mode === "year"} onChange={() => setMode("year")} /> Selected year
          </label>
          <label className={mode === "yoy" ? "on" : ""}>
            <input type="radio" name="mode" checked={mode === "yoy"} onChange={() => setMode("yoy")} /> Year over year
          </label>
        </fieldset>
        {mode === "year" ? (
          <>
            <label className="field">
              Fiscal year{" "}
              <select value={period} onChange={(e) => (setPeriod(e.target.value), setVintagePick(null))}>
                {periods.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </label>
            {vintagesFor.length > 1 && (
              <label className="field">
                As published in{" "}
                <select value={rf.vintage} onChange={(e) => setVintagePick(e.target.value)}>
                  {vintagesFor.map((x) => (
                    <option key={x.vintage} value={x.vintage}>
                      {filingLabel(r, x.vintage)} ({x.vintage})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </>
        ) : (
          <label className="field">
            Comparison{" "}
            <select value={pair} onChange={(e) => setPair(e.target.value)}>
              {pairs.map((d) => (
                <option key={`${d.vintage}|${d.to}`} value={`${d.vintage}|${d.to}`}>
                  {d.to} vs {d.from} ({filingLabel(r, d.vintage)})
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {mode === "year" ? <SelectedYear r={r} rf={rf} /> : <YearOverYear r={r} pair={pair} />}
    </article>
  );
}

export default function Page() {
  return <Ready>{(r) => <RollforwardView r={r} />}</Ready>;
}
