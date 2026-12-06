"""Extraction robustness: layout variation is tolerated; ambiguity and schema drift are refused."""

from __future__ import annotations

import pytest

from conftest import ACC_2025, ctx, make_table_html, originals_available
from filingtrace.engine import build_review
from filingtrace.extract import AmbiguousTable, PeriodMismatch, TableNotFound, UnsupportedSchema, extract_table
from filingtrace.specs import NONACCRUAL_ACTIVITY

EXPECTED_2025 = {"beginning_balance": 3926, "additions": 4506, "reductions.principal_payments_and_other": 962, "reductions.sales": 760,
                 "reductions.charge_offs": 643, "reductions.returned_to_performing": 1200,
                 "reductions.foreclosures_and_other_liquidations": 194, "reductions.total": 3759, "net_change": 747, "ending_balance": 4673}


def values(ex, period):
    return {f.measure: f.value for f in ex.facts if f.period == period}


def test_synthetic_good_case():
    ex = extract_table(make_table_html(), NONACCRUAL_ACTIVITY, ctx())
    assert values(ex, "FY2025") == EXPECTED_2025
    assert values(ex, "FY2024")["net_change"] == -277
    assert ex.units == "USD_millions"
    assert {f.locator.printed_page for f in ex.facts} == {116}


def test_column_order_change_maps_by_header():
    ex = extract_table(make_table_html(years=(2024, 2025)), NONACCRUAL_ACTIVITY, ctx())
    assert values(ex, "FY2025") == EXPECTED_2025
    assert values(ex, "FY2024")["beginning_balance"] == 4203


@pytest.mark.parametrize("kw", [{"noisy_markup": True}, {"multirow_header": True}, {"hidden_duplicates": True},
                                {"noisy_markup": True, "hidden_duplicates": True, "multirow_header": True}])
def test_markup_whitespace_multirow_and_doubled_css_text(kw):
    ex = extract_table(make_table_html(**kw), NONACCRUAL_ACTIVITY, ctx())
    assert values(ex, "FY2025") == EXPECTED_2025


def test_doubled_text_would_corrupt_without_hidden_suppression():
    # sanity check of the test itself: visible duplication is caught as unparseable, not silently summed
    html = make_table_html().replace("<span style='font-weight:400'>4,506</span>", "<span>4,506</span><span>4,506</span>")
    with pytest.raises(UnsupportedSchema):
        extract_table(html, NONACCRUAL_ACTIVITY, ctx())


def test_ambiguous_duplicate_tables_refused():
    html = make_table_html() + make_table_html()
    with pytest.raises(AmbiguousTable) as e:
        extract_table(html, NONACCRUAL_ACTIVITY, ctx())
    assert len([c for c in e.value.diagnostics if c["accepted"]]) == 2


def test_wholesale_table_rejected_by_scope_and_title():
    html = make_table_html(title="Wholesale nonaccrual loan activity",
                           scope="The following table presents the change in the nonaccrual loan portfolio for the years ended December 31, 2025 and 2024.")
    with pytest.raises(TableNotFound) as e:
        extract_table(html, NONACCRUAL_ACTIVITY, ctx())
    gates = e.value.diagnostics[0]["gates"]
    assert gates["title"] is False and gates["scope_cue"] is False


def test_scope_mismatch_refused():
    html = make_table_html(scope="The following table presents changes in consumer, including credit card, nonaccrual loans for the years ended December 31, 2025 and 2024.")
    with pytest.raises(TableNotFound):
        extract_table(html, NONACCRUAL_ACTIVITY, ctx())


def test_malformed_truncated_document_refused():
    html = make_table_html()
    with pytest.raises((TableNotFound, UnsupportedSchema)):
        extract_table(html[: html.find("Total reductions") - 40], NONACCRUAL_ACTIVITY, ctx())


def test_missing_units_refused():
    with pytest.raises(TableNotFound) as e:
        extract_table(make_table_html(units=""), NONACCRUAL_ACTIVITY, ctx())
    assert e.value.diagnostics[0]["gates"]["units"] is False


def test_period_mismatch_refused():
    with pytest.raises(PeriodMismatch):
        extract_table(make_table_html(years=(2025, 2024)), NONACCRUAL_ACTIVITY, ctx(years=(2024, 2023)))


def test_unsupported_row_with_values_refused():
    html = make_table_html().replace("Net changes", "Transfers in")
    with pytest.raises(UnsupportedSchema):
        extract_table(html, NONACCRUAL_ACTIVITY, ctx())


def test_unknown_reduction_component_kept_and_flagged():
    html = make_table_html().replace(">Sales<", ">Modifications<")
    ex = extract_table(html, NONACCRUAL_ACTIVITY, ctx())
    measures = {f.measure for f in ex.facts}
    assert "reductions.other.modifications" in measures
    assert any("Unrecognised component" in d["message"] for d in ex.diagnostics)
    sales = [f for f in ex.facts if f.measure == "reductions.sales"]
    assert all(f.status == "missing" for f in sales)


def test_missing_row_is_preserved_as_missing_and_checks_incomplete():
    rows = ["Beginning balance", "Additions:", "Reductions:", "Principal payments and other", "Charge-offs",
            "Returned to performing status", "Foreclosures and other liquidations", "Total reductions", "Net changes", "Ending balance"]
    ex = extract_table(make_table_html(rows=rows), NONACCRUAL_ACTIVITY, ctx())
    sales = [f for f in ex.facts if f.measure == "reductions.sales"]
    assert [f.status for f in sales] == ["missing", "missing"] and all(f.value is None for f in sales)
    r = build_review(ex.facts, [])
    st = {c["control"]: c["status"] for c in r["checks"] if c["period"] == "FY2025" and c["control"].startswith("RF")}
    assert st["RF-5"] == "incomplete"
    # a missing component is a dependency gap: the remaining arithmetic cannot be called a pass or a fail
    assert st["RF-1"] == "incomplete" or st["RF-1"] == "fail"


def test_blank_cell_is_not_zero():
    html = make_table_html().replace("<td colspan='2'><span style='font-weight:400'>760</span></td>", "<td colspan='2'></td>")
    ex = extract_table(html, NONACCRUAL_ACTIVITY, ctx())
    f = next(f for f in ex.facts if f.measure == "reductions.sales" and f.period == "FY2025")
    assert (f.status, f.value) == ("blank", None)
    r = build_review(ex.facts, [])
    rf1 = next(c for c in r["checks"] if c["id"].startswith("RF-1:FY2025"))
    assert rf1["status"] == "incomplete" and rf1["computed"] is None


def test_dash_and_explicit_zero_are_distinct_values():
    html = make_table_html().replace(">760<", ">—<").replace(">803<", ">0<")
    ex = extract_table(html, NONACCRUAL_ACTIVITY, ctx())
    d = next(f for f in ex.facts if f.measure == "reductions.sales" and f.period == "FY2025")
    z = next(f for f in ex.facts if f.measure == "reductions.sales" and f.period == "FY2024")
    assert (d.status, d.value) == ("dash", 0)
    assert (z.status, z.value) == ("zero", 0)
    r = build_review(ex.facts, [])
    rf1 = next(c for c in r["checks"] if c["id"].startswith("RF-1:FY2025"))
    assert rf1["status"] == "fail" and rf1["variance"] == -760  # dash = nil: the published total no longer foots


def test_sign_error_detected_not_double_negated():
    html = make_table_html().replace(">760<", ">(760)<")
    ex = extract_table(html, NONACCRUAL_ACTIVITY, ctx())
    r = build_review(ex.facts, [])
    st = {c["control"]: c for c in r["checks"] if c["period"] == "FY2025" and c["vintage"] == ACC_2025}
    assert st["RF-4"]["status"] == "fail"
    assert st["RF-1"]["status"] == "fail" and st["RF-1"]["computed"] == 3759 - 2 * 760


@pytest.mark.skipif(not originals_available(), reason="full SEC originals not cached")
def test_full_filing_has_two_title_candidates_and_only_consumer_is_accepted():
    from filingtrace.pipeline import load_sources, run

    r = run(load_sources("original"))
    for sid in ("jpm-10k-fy2025", "jpm-10k-fy2024"):
        ident = next(i for i in r["extraction"]["identification"] if i["source_id"] == sid and i["spec"] == "consumer_nonaccrual_activity")
        assert ident["tables_scanned"] > 600
        titles = {c["title"]: c["accepted"] for c in ident["candidates"]}
        assert titles == {"Nonaccrual loan activity": True, "Wholesale nonaccrual loan activity": False}
