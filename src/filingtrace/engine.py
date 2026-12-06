"""Pure calculation and comparison engine.

Input: normalized reported facts (``model.Fact``) plus source-statement claims. Output: plain
JSON-ready dicts. No I/O, no parsing, no presentation. The CLI, API, exports and tests all call
``build_review`` and therefore share one set of canonical results.

Sign convention (applied exactly once, in ``_contribution``): additions add their published
value; reduction components are published as positive magnitudes and are subtracted. A reduction
published with a negative sign is *not* re-signed; it fails control RF-4 and, because it is
still subtracted once as published, also breaks RF-1/RF-3, so a sign error is never hidden.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from . import ENGINE_VERSION, EXTRACTOR_VERSION, SCHEMA_VERSION
from .model import Fact

RF_SCOPE = "consumer-ex-card-nonaccrual-loans"
NPA_SCOPE = "consumer-ex-card-nonperforming-assets"
COMPONENT_ORDER = (
    "reductions.principal_payments_and_other",
    "reductions.sales",
    "reductions.charge_offs",
    "reductions.returned_to_performing",
    "reductions.foreclosures_and_other_liquidations",
)

CONTROLS = {
    "RF-1": "Detailed reductions sum to the reported total reductions",
    "RF-2": "Additions less detailed reductions equal the reported net change",
    "RF-3": "Opening + additions − detailed reductions equal the reported ending balance",
    "RF-4": "Flows are published as non-negative magnitudes (sign convention)",
    "RF-5": "Every required line is present with a usable value",
    "CT-1": "Opening balance equals the prior period's ending balance",
    "CV-1": "FY2024 line items agree across the two filing vintages",
    "XT-1": "Roll-forward endpoints tie to total nonaccrual loans in the nonperforming assets table",
    "XT-2": "Residential real estate + auto and other equal total nonaccrual loans",
}

REQUIRED_RF = ("beginning_balance", "additions", *COMPONENT_ORDER, "reductions.total", "net_change", "ending_balance")


def fmt(v: int | None) -> str:
    if v is None:
        return "n/a"
    return f"({abs(v):,})" if v < 0 else f"{v:,}"


def fmt_signed(v: int | None) -> str:
    if v is None:
        return "n/a"
    return f"+{v:,}" if v > 0 else (f"−{abs(v):,}" if v < 0 else "0")


def _contribution(f: Fact) -> int | None:
    if f.value is None:
        return None
    if f.role == "reduction_component":
        return -f.value
    return f.value


class FactIndex:
    def __init__(self, facts: list[Fact]):
        self.facts = facts
        self.by = {(f.scope, f.measure, f.period, f.vintage): f for f in facts}

    def get(self, scope: str, measure: str, period: str, vintage: str) -> Fact | None:
        return self.by.get((scope, measure, period, vintage))

    def vintages(self, scope: str) -> list[str]:
        return sorted({f.vintage for f in self.facts if f.scope == scope}, key=lambda v: self.fiscal_year(v))

    def fiscal_year(self, vintage: str) -> int:
        return next(f.filing_fiscal_year for f in self.facts if f.vintage == vintage)

    def periods(self, scope: str, vintage: str) -> list[str]:
        return sorted({f.period for f in self.facts if f.scope == scope and f.vintage == vintage})

    def components(self, period: str, vintage: str) -> list[Fact]:
        comps = [f for f in self.facts if f.scope == RF_SCOPE and f.period == period and f.vintage == vintage and f.role == "reduction_component"]
        order = {m: i for i, m in enumerate(COMPONENT_ORDER)}
        return sorted(comps, key=lambda f: (order.get(f.measure, 99), f.measure))


def _check(control: str, vintage: str | None, period: str | None, status: str, *, expected=None, computed=None,
           formula: str = "", inputs: list[str] | None = None, message: str = "", extra: dict | None = None,
           suffix: str = "") -> dict:
    variance = None
    if isinstance(expected, int) and isinstance(computed, int):
        variance = computed - expected
    out = {
        "id": ":".join(x for x in (control, period or "", vintage or "", suffix) if x),
        "control": control,
        "name": CONTROLS[control],
        "vintage": vintage,
        "period": period,
        "status": status,
        "expected": expected,
        "computed": computed,
        "variance": variance,
        "formula": formula,
        "inputs": inputs or [],
        "message": message,
    }
    if extra:
        out.update(extra)
    return out


def _status_eq(expected: int | None, computed: int | None) -> str:
    if expected is None or computed is None:
        return "incomplete"
    return "pass" if expected == computed else "fail"


def rollforward(ix: FactIndex, period: str, vintage: str) -> tuple[dict, list[dict]]:
    g = lambda m: ix.get(RF_SCOPE, m, period, vintage)  # noqa: E731
    opening, additions, total, net, closing = g("beginning_balance"), g("additions"), g("reductions.total"), g("net_change"), g("ending_balance")
    comps = ix.components(period, vintage)
    checks: list[dict] = []

    missing = [m for m in REQUIRED_RF if (g(m) is None or g(m).value is None)]
    present_keys = [g(m).key for m in REQUIRED_RF if g(m) is not None]
    checks.append(_check(
        "RF-5", vintage, period, "pass" if not missing else "incomplete",
        formula=f"{len(REQUIRED_RF) - len(missing)} of {len(REQUIRED_RF)} required lines usable",
        inputs=present_keys,
        message="All required lines present." if not missing else "Missing or blank: " + ", ".join(missing),
        extra={"missing": missing},
    ))

    sign_bad = [f for f in [additions, *comps, total] if f is not None and f.value is not None and f.value < 0]
    checks.append(_check(
        "RF-4", vintage, period, "fail" if sign_bad else "pass",
        formula="additions ≥ 0, each reduction ≥ 0, total reductions ≥ 0 (as published)",
        inputs=[f.key for f in [additions, *comps, total] if f is not None],
        message=("Negative published flow: " + ", ".join(f"{f.label} {f.raw_text}" for f in sign_bad)) if sign_bad
        else "Reductions are published as positive magnitudes and subtracted once.",
    ))

    contribs = [_contribution(c) for c in comps]
    red_sum = None if (not comps or any(c is None for c in contribs)) else -sum(contribs)  # type: ignore[arg-type]
    checks.append(_check(
        "RF-1", vintage, period, _status_eq(total.value if total else None, red_sum),
        expected=total.value if total else None, computed=red_sum,
        formula=" + ".join(fmt(c.value) for c in comps) + f" = {fmt(red_sum)}  vs reported {fmt(total.value if total else None)}",
        inputs=[c.key for c in comps] + ([total.key] if total else []),
    ))

    net_rc = None if (additions is None or additions.value is None or red_sum is None) else additions.value - red_sum
    checks.append(_check(
        "RF-2", vintage, period, _status_eq(net.value if net else None, net_rc),
        expected=net.value if net else None, computed=net_rc,
        formula=f"{fmt(additions.value if additions else None)} − {fmt(red_sum)} = {fmt_signed(net_rc)}  vs reported {fmt(net.value if net else None)}",
        inputs=[k for k in [additions.key if additions else None] + [c.key for c in comps] + [net.key if net else None] if k],
    ))

    close_rc = None if (opening is None or opening.value is None or net_rc is None) else opening.value + net_rc
    checks.append(_check(
        "RF-3", vintage, period, _status_eq(closing.value if closing else None, close_rc),
        expected=closing.value if closing else None, computed=close_rc,
        formula=f"{fmt(opening.value if opening else None)} + {fmt(additions.value if additions else None)} − {fmt(red_sum)} = {fmt(close_rc)}  vs reported {fmt(closing.value if closing else None)}",
        inputs=[k for k in [opening.key if opening else None, additions.key if additions else None] + [c.key for c in comps] + [closing.key if closing else None] if k],
    ))

    def fv(f):
        return None if f is None else {"key": f.key, "value": f.value, "status": f.status, "raw": f.raw_text, "label": f.label}

    rf = {
        "vintage": vintage,
        "period": period,
        "units": (opening or closing or total).units if (opening or closing or total) else None,
        "opening": fv(opening),
        "additions": fv(additions),
        "components": [dict(fv(c), measure=c.measure, contribution=_contribution(c)) for c in comps],
        "reductions_reported": fv(total),
        "net_change_reported": fv(net),
        "closing_reported": fv(closing),
        "recomputed": {"reductions": red_sum, "net_change": net_rc, "closing": close_rc},
        "check_ids": [c["id"] for c in checks],
    }
    return rf, checks


def continuity(ix: FactIndex) -> list[dict]:
    """CT-1 within each vintage, and across vintages where scope and units are comparable."""
    checks = []
    pairs: list[tuple[Fact, Fact, str]] = []
    vintages = ix.vintages(RF_SCOPE)
    for v in vintages:
        ps = ix.periods(RF_SCOPE, v)
        for a, b in zip(ps, ps[1:]):
            prev_close, open_ = ix.get(RF_SCOPE, "ending_balance", a, v), ix.get(RF_SCOPE, "beginning_balance", b, v)
            if prev_close and open_:
                pairs.append((prev_close, open_, "within vintage"))
    for v_old, v_new in zip(vintages, vintages[1:]):
        for b in ix.periods(RF_SCOPE, v_new):
            a = f"FY{int(b[2:]) - 1}"
            if a in ix.periods(RF_SCOPE, v_old) and b not in ix.periods(RF_SCOPE, v_old):
                prev_close, open_ = ix.get(RF_SCOPE, "ending_balance", a, v_old), ix.get(RF_SCOPE, "beginning_balance", b, v_new)
                if prev_close and open_:
                    pairs.append((prev_close, open_, "across vintages"))
    for prev_close, open_, basis in pairs:
        comparable = prev_close.units == open_.units and prev_close.scope == open_.scope
        status = "incomparable" if not comparable else _status_eq(prev_close.value, open_.value)
        checks.append(_check(
            "CT-1", open_.vintage, open_.period, status,
            expected=prev_close.value, computed=open_.value,
            formula=f"opening {open_.period} {fmt(open_.value)} vs ending {prev_close.period} {fmt(prev_close.value)}",
            inputs=[prev_close.key, open_.key],
            message=f"{basis}: {prev_close.period} ending ({_short(prev_close.vintage)}) → {open_.period} opening ({_short(open_.vintage)})"
            + ("" if comparable else f"; units {prev_close.units} vs {open_.units}"),
            extra={"basis": basis, "from_vintage": prev_close.vintage},
            suffix="cross" if basis == "across vintages" else "within",
        ))
    return checks


def _short(accession: str) -> str:
    return accession


def comparative(ix: FactIndex) -> tuple[dict | None, list[dict]]:
    """CV-1: every overlapping period/measure published in two vintages."""
    vintages = ix.vintages(RF_SCOPE)
    if len(vintages) < 2:
        return None, []
    older, newer = vintages[0], vintages[-1]
    overlap = sorted(set(ix.periods(RF_SCOPE, older)) & set(ix.periods(RF_SCOPE, newer)))
    if not overlap:
        return None, []
    period = overlap[-1]
    measures = list(REQUIRED_RF)
    for f in ix.facts:
        if f.scope == RF_SCOPE and f.period == period and f.measure not in measures:
            measures.append(f.measure)
    rows = []
    for m in measures:
        left, right = ix.get(RF_SCOPE, m, period, older), ix.get(RF_SCOPE, m, period, newer)
        reason = ""
        if left is None or right is None or left.value is None or right.value is None:
            status = "missing"
            reason = "not published in " + (" and ".join(
                n for n, f in (("the original filing", left), ("the later filing", right)) if f is None or f.value is None))
        elif left.units != right.units:
            status, reason = "incomparable", f"units differ: {left.units} vs {right.units}"
        elif left.scope != right.scope or left.period_type != right.period_type:
            status, reason = "incomparable", "scope or period basis differs"
        elif left.value == right.value:
            status = "match"
        else:
            status, reason = "break", f"later filing differs by {fmt_signed(right.value - left.value)}"
        label = (left or right).label if (left or right) else m
        rows.append({
            "measure": m,
            "label": label,
            "original": None if left is None else {"key": left.key, "value": left.value, "status": left.status, "raw": left.raw_text, "units": left.units},
            "comparative": None if right is None else {"key": right.key, "value": right.value, "status": right.status, "raw": right.raw_text, "units": right.units},
            "difference": (right.value - left.value) if (status in {"match", "break"}) else None,
            "status": status,
            "reason": reason,
        })
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("match", "break", "incomparable", "missing")}
    if counts["break"]:
        overall = "fail"
    elif counts["incomparable"]:
        overall = "incomparable"
    elif counts["missing"]:
        overall = "incomplete"
    else:
        overall = "pass"
    check = _check(
        "CV-1", newer, period, overall,
        formula=f"{counts['match']} match, {counts['break']} break, {counts['incomparable']} incomparable, {counts['missing']} missing of {len(rows)} rows",
        inputs=[r[s]["key"] for r in rows for s in ("original", "comparative") if r[s]],
        message="A difference prompts review of the later filing's explanation; it does not by itself establish a restatement.",
        extra={"original_vintage": older, "comparative_vintage": newer, "breaks": [r["measure"] for r in rows if r["status"] == "break"]},
    )
    return {"period": period, "original_vintage": older, "comparative_vintage": newer, "rows": rows, "counts": counts, "status": overall}, [check]


def npa_ties(ix: FactIndex) -> tuple[list[dict], list[dict]]:
    checks, composition = [], []
    for v in ix.vintages(NPA_SCOPE):
        for date in ix.periods(NPA_SCOPE, v):
            rre, auto, total = (ix.get(NPA_SCOPE, m, date, v) for m in ("nonaccrual.residential_real_estate", "nonaccrual.auto_and_other", "nonaccrual.total"))
            s = None if not (rre and auto and rre.value is not None and auto.value is not None) else rre.value + auto.value
            checks.append(_check(
                "XT-2", v, date, _status_eq(total.value if total else None, s),
                expected=total.value if total else None, computed=s,
                formula=f"{fmt(rre.value if rre else None)} + {fmt(auto.value if auto else None)} = {fmt(s)}  vs reported {fmt(total.value if total else None)}",
                inputs=[f.key for f in (rre, auto, total) if f],
            ))
            year = int(date[:4])
            closing = ix.get(RF_SCOPE, "ending_balance", f"FY{year}", v)
            opening = ix.get(RF_SCOPE, "beginning_balance", f"FY{year + 1}", v)
            for rf_fact, label in ((closing, "ending"), (opening, "opening")):
                if rf_fact is None or total is None:
                    continue
                comparable = rf_fact.units == total.units
                checks.append(_check(
                    "XT-1", v, rf_fact.period, "incomparable" if not comparable else _status_eq(total.value, rf_fact.value),
                    expected=total.value, computed=rf_fact.value,
                    formula=f"roll-forward {label} {rf_fact.period} {fmt(rf_fact.value)} vs total nonaccrual loans at {date} {fmt(total.value)}",
                    inputs=[rf_fact.key, total.key],
                    suffix=label,
                ))
            share = None
            if rre and total and rre.value is not None and total.value:
                share = _ratio(rre.value, total.value)
            composition.append({
                "vintage": v, "date": date,
                "residential_real_estate": None if not rre else {"key": rre.key, "value": rre.value},
                "auto_and_other": None if not auto else {"key": auto.key, "value": auto.value},
                "total": None if not total else {"key": total.key, "value": total.value},
                "residential_share": share,
            })
    return composition, checks


def _ratio(num: int, den: int) -> dict:
    fr = Fraction(num, den)
    dec = (Decimal(fr.numerator) / Decimal(fr.denominator))
    return {
        "numerator": num,
        "denominator": den,
        "exact": f"{num}/{den}",
        "decimal": str(dec.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)),
        "percent_display": f"{(dec * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%",
    }


def drivers(rfs: dict[tuple[str, str], dict], ix: FactIndex, vintage: str, prev: str, cur: str) -> dict | None:
    a, b = rfs.get((vintage, prev)), rfs.get((vintage, cur))
    if not a or not b:
        return None
    ra, rb = a["recomputed"], b["recomputed"]
    if None in (ra["reductions"], rb["reductions"], a["additions"]["value"] if a["additions"] else None, b["additions"]["value"] if b["additions"] else None):
        return {"vintage": vintage, "from": prev, "to": cur, "status": "incomplete"}
    add_a, add_b = a["additions"]["value"], b["additions"]["value"]
    comps = []
    for cb in b["components"]:
        ca = next((c for c in a["components"] if c["measure"] == cb["measure"]), None)
        if ca is None or ca["value"] is None or cb["value"] is None:
            continue
        delta = cb["value"] - ca["value"]
        comps.append({"measure": cb["measure"], "label": cb["label"], "from": ca["value"], "to": cb["value"], "delta": delta,
                      "effect_on_net": -delta, "keys": [ca["key"], cb["key"]]})
    swing = rb["net_change"] - ra["net_change"]
    add_delta = add_b - add_a
    red_delta = rb["reductions"] - ra["reductions"]
    closing_change = (b["closing_reported"]["value"] - a["closing_reported"]["value"]) if (a["closing_reported"] and b["closing_reported"] and a["closing_reported"]["value"] is not None and b["closing_reported"]["value"] is not None) else None
    opening_prev_close = a["closing_reported"]["value"] if a["closing_reported"] else None
    ratios = []
    if opening_prev_close and closing_change is not None:
        ratios.append(dict(id="closing_growth", label=f"Ending balance change, {cur} vs {prev}", **_ratio(closing_change, opening_prev_close)))
    if add_a:
        ratios.append(dict(id="additions_growth", label=f"Additions change, {cur} vs {prev}", **_ratio(add_delta, add_a)))
    if ra["reductions"]:
        ratios.append(dict(id="reductions_growth", label=f"Total reductions change, {cur} vs {prev}", **_ratio(red_delta, ra["reductions"])))
    for c in b["components"]:
        if c["value"] is not None and rb["reductions"]:
            ratios.append(dict(id=f"share:{c['measure']}", label=f"{c['label']} share of {cur} reductions", **_ratio(c["value"], rb["reductions"])))
    identity = swing == add_delta - red_delta
    return {
        "vintage": vintage,
        "from": prev,
        "to": cur,
        "status": "ok",
        "closing": {"from": a["closing_reported"]["value"], "to": b["closing_reported"]["value"], "change": closing_change},
        "net_change": {"from": ra["net_change"], "to": rb["net_change"], "swing": swing},
        "additions": {"from": add_a, "to": add_b, "delta": add_delta, "effect_on_net": add_delta, "keys": [a["additions"]["key"], b["additions"]["key"]]},
        "reductions": {"from": ra["reductions"], "to": rb["reductions"], "delta": red_delta, "effect_on_net": -red_delta},
        "components": comps,
        "identity": {
            "formula": f"net-flow swing {fmt_signed(swing)} = additions {fmt_signed(add_delta)} − reductions {fmt_signed(red_delta)}",
            "holds": identity,
        },
        "ratios": ratios,
    }


def digest_of(facts: list[Fact], checks: list[dict], narratives: list[dict]) -> str:
    payload = {
        "schema": SCHEMA_VERSION,
        "extractor": EXTRACTOR_VERSION,
        "engine": ENGINE_VERSION,
        "facts": sorted((asdict(f) for f in facts), key=lambda d: d["key"]),
        "checks": sorted(({k: c[k] for k in ("id", "status", "expected", "computed", "variance")} for c in checks), key=lambda c: c["id"]),
        "narratives": sorted((n["claim_id"] + "|" + n["vintage"] + "|" + n["statement"]) for n in narratives),
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(blob).hexdigest()


def build_review(facts: list[Fact], narratives: list[dict]) -> dict:
    ix = FactIndex(facts)
    rfs: dict[tuple[str, str], dict] = {}
    checks: list[dict] = []
    for v in ix.vintages(RF_SCOPE):
        for p in ix.periods(RF_SCOPE, v):
            rf, cs = rollforward(ix, p, v)
            rfs[(v, p)] = rf
            checks.extend(cs)
    checks.extend(continuity(ix))
    comp, cv_checks = comparative(ix)
    checks.extend(cv_checks)
    composition, xt_checks = npa_ties(ix)
    checks.extend(xt_checks)

    vintages = ix.vintages(RF_SCOPE)
    latest = vintages[-1] if vintages else None
    drv = []
    for v in vintages:
        ps = ix.periods(RF_SCOPE, v)
        for prev, cur in zip(ps, ps[1:]):
            d = drivers(rfs, ix, v, prev, cur)
            if d:
                drv.append(d)

    # Series: each fiscal year from the filing that first reports it as the current year,
    # i.e. FY2025 from the 2025 10-K and FY2024/FY2023 from the 2024 10-K.
    series = []
    for p in sorted({p for (_, p) in rfs}):
        own = [v for v in vintages if p == f"FY{ix.fiscal_year(v)}"]
        v = own[0] if own else max((v for (v, pp) in rfs if pp == p), key=ix.fiscal_year)
        rf = rfs[(v, p)]
        series.append({
            "period": p,
            "vintage": v,
            "basis": "current-year column" if own else "prior-year comparative column",
            "opening": rf["opening"]["value"] if rf["opening"] else None,
            "additions": rf["additions"]["value"] if rf["additions"] else None,
            "reductions_reported": rf["reductions_reported"]["value"] if rf["reductions_reported"] else None,
            "reductions_recomputed": rf["recomputed"]["reductions"],
            "net_change_reported": rf["net_change_reported"]["value"] if rf["net_change_reported"] else None,
            "net_change_recomputed": rf["recomputed"]["net_change"],
            "closing_reported": rf["closing_reported"]["value"] if rf["closing_reported"] else None,
            "closing_recomputed": rf["recomputed"]["closing"],
        })

    counts = {s: sum(1 for c in checks if c["status"] == s) for s in ("pass", "fail", "incomplete", "incomparable")}
    headline = next((d for d in drv if d["vintage"] == latest and d.get("status") == "ok" and d["to"] == f"FY{ix.fiscal_year(latest)}"), None) if latest else None
    review = {
        "digest": digest_of(facts, checks, narratives),
        "versions": {"schema": SCHEMA_VERSION, "extractor": EXTRACTOR_VERSION, "engine": ENGINE_VERSION},
        "facts": [f.to_dict() for f in sorted(facts, key=lambda f: f.key)],
        "rollforwards": [rfs[k] for k in sorted(rfs, key=lambda k: (ix.fiscal_year(k[0]), k[1]))],
        "series": series,
        "checks": checks,
        "check_counts": counts,
        "controls": CONTROLS,
        "comparative": comp,
        "composition": composition,
        "drivers": drv,
        "headline": headline,
        "narratives": narratives,
    }
    review["interpretation"] = interpretation(review)
    return review


def interpretation(review: dict) -> dict:
    """Three clearly separated layers. Numbers are derived; prose is templated from them."""
    h = review.get("headline")
    fails = [c for c in review["checks"] if c["status"] != "pass"]
    reported, decomposition, analyst, open_q = [], [], [], []
    if h and h.get("status") == "ok":
        reported.append(f"Ending balance {h['to']}: {fmt(h['closing']['to'])} (USD millions), versus {fmt(h['closing']['from'])} for {h['from']}.")
        reported.append(f"Additions {fmt(h['additions']['to'])} vs {fmt(h['additions']['from'])}; total reductions {fmt(h['reductions']['to'])} vs {fmt(h['reductions']['from'])}.")
        decomposition.append(f"Ending balance changed {fmt_signed(h['closing']['change'])}. Net flow moved from {fmt_signed(h['net_change']['from'])} to {fmt_signed(h['net_change']['to'])}, a swing of {fmt_signed(h['net_change']['swing'])}.")
        decomposition.append(f"The swing is additions {fmt_signed(h['additions']['delta'])} less reductions {fmt_signed(h['reductions']['delta'])} (identity {'holds' if h['identity']['holds'] else 'does NOT hold'}).")
        biggest = sorted(h["components"], key=lambda c: -abs(c["delta"]))[:2]
        if biggest:
            decomposition.append("Largest reduction movements: " + "; ".join(f"{c['label']} {fmt_signed(c['delta'])}" for c in biggest) + ".")
        analyst.append(
            f"The higher {h['to']} ending balance is driven arithmetically by inflows: additions rose {fmt_signed(h['additions']['delta'])} "
            f"while reductions rose only {fmt_signed(h['reductions']['delta'])}."
        )
    for n in review["narratives"]:
        if h and n["vintage"] == h["vintage"]:
            analyst.append("The filing's own explanation for residential real estate is cited as a source statement (see evidence); "
                           "the activity table does not split additions by cause, so the portion of the additions increase attributable to it is not quantifiable from this disclosure.")
    open_q.extend([
        "Additions are a single line: the table does not disaggregate inflows by product, cause or forbearance status.",
        "Flows are not split between residential real estate and auto and other; product composition is only available at year-end (nonperforming assets table).",
        "'Charge-offs' here is the charge-off reduction of nonaccrual balances, not total consumer net charge-offs, and the table contains no provision for credit losses.",
        "'Principal payments and other' and 'Foreclosures and other liquidations' combine sub-categories the filing does not quantify.",
    ])
    if fails:
        open_q.insert(0, f"{len(fails)} control(s) did not pass: " + ", ".join(sorted({c['control'] for c in fails})) + ". Review before relying on the figures.")
    return {"reported": reported, "decomposition": decomposition, "analyst": analyst, "open_questions": open_q}
