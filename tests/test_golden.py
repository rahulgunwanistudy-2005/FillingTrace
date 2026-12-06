"""Golden checks against independently transcribed filing values."""

from __future__ import annotations

import pytest

from conftest import ACC_2024, ACC_2025, GOLDEN, GOLDEN_COMPONENTS, originals_available


def _fact(review, measure, period, vintage, table="consumer_nonaccrual_activity"):
    return next(f for f in review["facts"] if f["measure"] == measure and f["period"] == period and f["vintage"] == vintage and f["table"] == table)


def test_series_matches_golden(review):
    series = {s["period"]: s for s in review["series"]}
    assert set(series) == set(GOLDEN)
    for p, g in GOLDEN.items():
        s = series[p]
        assert s["opening"] == g["opening"]
        assert s["additions"] == g["additions"]
        assert s["reductions_reported"] == g["reductions"]
        assert s["reductions_recomputed"] == g["reductions"]
        assert s["net_change_reported"] == g["net"]
        assert s["net_change_recomputed"] == g["net"]
        assert s["closing_reported"] == g["closing"]
        assert s["closing_recomputed"] == g["closing"]


def test_series_uses_the_specified_vintages(review):
    series = {s["period"]: s["vintage"] for s in review["series"]}
    assert series == {"FY2025": ACC_2025, "FY2024": ACC_2024, "FY2023": ACC_2024}


@pytest.mark.parametrize("key,expected", GOLDEN_COMPONENTS.items())
def test_reduction_components_line_by_line(review, key, expected):
    fy, period = key
    acc = ACC_2025 if fy == 2025 else ACC_2024
    measures = ["reductions.principal_payments_and_other", "reductions.sales", "reductions.charge_offs",
                "reductions.returned_to_performing", "reductions.foreclosures_and_other_liquidations"]
    assert tuple(_fact(review, m, period, acc)["value"] for m in measures) == expected


def test_reductions_are_positive_magnitudes_subtracted_once(review):
    f = _fact(review, "reductions.sales", "FY2025", ACC_2025)
    assert f["value"] == 760 and f["raw_text"] == "760"
    rf = next(r for r in review["rollforwards"] if r["vintage"] == ACC_2025 and r["period"] == "FY2025")
    sales = next(c for c in rf["components"] if c["measure"] == "reductions.sales")
    assert sales["contribution"] == -760


def test_net_change_sign_from_parentheses(review):
    f = _fact(review, "net_change", "FY2024", ACC_2025)
    assert f["raw_text"] == "(277)" and f["value"] == -277


def test_headline_drivers(review):
    h = review["headline"]
    assert (h["from"], h["to"], h["vintage"]) == ("FY2024", "FY2025", ACC_2025)
    assert h["closing"]["change"] == 747
    assert h["net_change"] == {"from": -277, "to": 747, "swing": 1024}
    assert h["additions"]["delta"] == 1281
    assert h["reductions"]["delta"] == 257 and h["reductions"]["effect_on_net"] == -257
    assert h["identity"]["holds"] is True
    assert sum(c["delta"] for c in h["components"]) == 257
    ratios = {r["id"]: r for r in h["ratios"]}
    assert ratios["closing_growth"]["exact"] == "747/3926"
    assert ratios["closing_growth"]["decimal"] == "0.190270"


def test_every_control_passes_on_true_sources(review):
    assert review["check_counts"] == {"pass": 34, "fail": 0, "incomplete": 0, "incomparable": 0}
    controls = {c["control"] for c in review["checks"]}
    assert controls == {"RF-1", "RF-2", "RF-3", "RF-4", "RF-5", "CT-1", "CV-1", "XT-1", "XT-2"}


def test_fy2024_agrees_across_vintages(review):
    comp = review["comparative"]
    assert comp["period"] == "FY2024"
    assert comp["original_vintage"] == ACC_2024 and comp["comparative_vintage"] == ACC_2025
    assert len(comp["rows"]) == 10
    assert all(r["status"] == "match" for r in comp["rows"])


def test_locators_point_at_printed_pages_and_cells(review, loaded):
    by_acc = {ls.source.accession: ls for ls in loaded}
    for f in review["facts"]:
        loc = f["locator"]
        assert loc["printed_page"] == (116 if f["vintage"] == ACC_2025 else 124)
        ls = by_acc[f["vintage"]]
        cell = ls.text[loc["cell_char_start"] - ls.base_offset : loc["cell_char_end"] - ls.base_offset]
        assert cell.startswith("<td") and f["raw_text"].split()[0] in cell


def test_source_statement_is_captured(review):
    n = next(n for n in review["narratives"] if n["vintage"] == ACC_2025)
    assert "wildfires in Los Angeles County" in n["statement"]
    assert n["printed_page"] == 116


def test_digest_is_stable(review, loaded):
    from filingtrace.pipeline import run

    assert run(loaded)["digest"] == review["digest"]


def test_pinned_snapshot_digest(review):
    from filingtrace.cli import DIGEST_FILE

    assert DIGEST_FILE.read_text().strip() == review["digest"]


@pytest.mark.skipif(not originals_available(), reason="full SEC originals not cached (run `filingtrace fetch`)")
def test_full_originals_yield_identical_digest(review):
    from filingtrace.pipeline import load_sources, run
    from filingtrace.sources import verify_excerpts

    assert all(r["status"] == "verified" for r in verify_excerpts())
    assert run(load_sources("original"))["digest"] == review["digest"]
