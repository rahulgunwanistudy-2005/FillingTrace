"""Two independent negative scenarios must be caught by different controls."""

from __future__ import annotations

from filingtrace.pipeline import run_scenario


def _non_pass(r):
    return {c["control"] for c in r["checks"] if c["status"] != "pass"}


def test_rollforward_break_detected_only_by_arithmetic_controls(loaded):
    r = run_scenario("rollforward-break", list(loaded))
    assert r["test_mode"] is True and r["data_label"].startswith("TEST DATA")
    assert _non_pass(r) == {"RF-1", "RF-2", "RF-3"}
    rf1 = next(c for c in r["checks"] if c["id"].startswith("RF-1:FY2025"))
    assert (rf1["computed"], rf1["expected"], rf1["variance"]) == (3789, 3759, 30)
    assert r["comparative"]["status"] == "pass"


def test_balanced_comparative_drift_detected_only_by_cross_vintage_control(loaded):
    r = run_scenario("balanced-comparative-drift", list(loaded))
    assert _non_pass(r) == {"CV-1"}
    breaks = {row["measure"]: row["difference"] for row in r["comparative"]["rows"] if row["status"] == "break"}
    assert breaks == {"reductions.sales": 30, "reductions.returned_to_performing": -30}
    # the mutated column is internally balanced: every roll-forward control passes
    assert all(c["status"] == "pass" for c in r["checks"] if c["control"].startswith("RF"))


def test_the_two_failures_use_disjoint_controls(loaded):
    a = {c["control"] for c in run_scenario("rollforward-break", list(loaded))["checks"] if c["status"] == "fail"}
    b = {c["control"] for c in run_scenario("balanced-comparative-drift", list(loaded))["checks"] if c["status"] == "fail"}
    assert a and b and not (a & b)


def test_units_drift_is_incomparable_not_converted(loaded):
    r = run_scenario("units-drift", list(loaded))
    assert r["check_counts"]["fail"] == 0
    assert r["comparative"]["status"] == "incomparable"
    assert all(row["status"] == "incomparable" for row in r["comparative"]["rows"])
    cross = next(c for c in r["checks"] if c["id"].endswith(":cross"))
    assert cross["status"] == "incomparable"


def test_mutations_never_touch_true_sources(loaded, review):
    before = [ls.text for ls in loaded]
    run_scenario("rollforward-break", list(loaded))
    assert [ls.text for ls in loaded] == before
    from filingtrace.pipeline import run

    assert run(list(loaded))["digest"] == review["digest"]
