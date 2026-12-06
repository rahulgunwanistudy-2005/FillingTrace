"""Exports: CSV, manifest, Excel formulas (independently recalculated) and the one-page memo."""

from __future__ import annotations

import csv
import io
import json

import pytest

from conftest import ACC_2024, ACC_2025, GOLDEN
from filingtrace.exports import ExportRefusedForTestData, render


def test_csv_contains_every_fact_with_locator(review):
    rows = list(csv.DictReader(io.StringIO(render("facts.csv", review)[0].decode())))
    assert len(rows) == len(review["facts"])
    end25 = next(r for r in rows if r["measure"] == "ending_balance" and r["period"] == "FY2025")
    assert end25["value"] == "4673" and end25["printed_page"] == "116" and end25["vintage_accession"] == ACC_2025
    assert end25["source_url"].startswith("https://www.sec.gov/Archives/edgar/data/19617/")
    assert int(end25["cell_char_start"]) > 4_000_000


def test_manifest_reproduces_digest_and_references(review):
    m = json.loads(render("manifest.json", review)[0])
    assert m["digest"] == review["digest"] and m["data_label"] == "true-source"
    assert {s["accession"] for s in m["sources"]} == {ACC_2025, ACC_2024}
    assert all(f["locator"]["cell_char_start"] for f in m["facts"] if f["status"] == "reported")


def _recalc(xlsx: bytes) -> dict:
    """Recalculate the workbook with the `formulas` engine (independent of openpyxl and of our Python engine)."""
    formulas = pytest.importorskip("formulas")
    import tempfile
    from pathlib import Path

    d = Path(tempfile.mkdtemp())
    p = d / "tieout.xlsx"
    p.write_bytes(xlsx)
    model = formulas.ExcelModel().loads(str(p)).finish()
    sol = model.calculate()
    out = {}
    for k, v in sol.items():
        ref = str(k).upper()
        if "!" in ref:
            sheet, cell = ref.split("!", 1)
            sheet = sheet.split("]")[-1].strip("'")
            val = v.value[0, 0] if hasattr(v, "value") else v
            out[(sheet, cell)] = val
    return out


def test_xlsx_formulas_recalculate_to_engine_values(review):
    from openpyxl import load_workbook

    data = render("tieout.xlsx", review)[0]
    wb = load_workbook(io.BytesIO(data))
    ws = wb["Rollforward"]
    header = {ws.cell(row=4, column=c).value.split("\n")[0] + "|" + ws.cell(row=4, column=c).value.split("(")[1].rstrip(")"): c
              for c in range(3, ws.max_column + 1) if ws.cell(row=4, column=c).value}
    labels = {ws.cell(row=r, column=1).value: r for r in range(1, ws.max_row + 1) if ws.cell(row=r, column=1).value}
    formula_cells = [(r, c) for r in range(1, ws.max_row + 1) for c in range(3, ws.max_column + 1)
                     if isinstance(ws.cell(row=r, column=c).value, str) and ws.cell(row=r, column=c).value.startswith("=")]
    assert len(formula_cells) >= 28  # 7 formulas x 4 columns + continuity
    vals = _recalc(data)

    def v(row_label, col_key):
        from openpyxl.utils import get_column_letter

        return vals[("ROLLFORWARD", f"{get_column_letter(header[col_key])}{labels[row_label]}")]

    for period, fy in (("FY2025", "FY2025 10-K"), ("FY2024", "FY2024 10-K"), ("FY2023", "FY2024 10-K")):
        key = f"{period}|{fy}"
        g = GOLDEN[period]
        assert v("Total reductions (recomputed: sum of detail)", key) == g["reductions"]
        assert v("Net change (recomputed: additions − reductions)", key) == g["net"]
        assert v("Ending balance (recomputed: opening + net change)", key) == g["closing"]
        assert v("RF-1 Reductions subtotal", key) == 0
        assert v("Column status", key) == "TIES"
    assert v("CT-1 Opening − prior ending (earlier filing)", "FY2025|FY2025 10-K") == 0
    # comparative + drivers sheets
    assert vals[("COMPARATIVE", "E16")] == 0  # COUNTIF of BREAK rows
    drivers = {k: x for k, x in vals.items() if k[0] == "DRIVERS"}
    assert 1024 in [x for x in drivers.values() if isinstance(x, (int, float))]
    assert "HOLDS" in drivers.values()


def test_xlsx_formulas_detect_a_break_when_inputs_change(review):
    """Change one reported constant in the workbook and the live formulas must flag BREAK."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(render("tieout.xlsx", review)[0]))
    ws = wb["Rollforward"]
    row = next(r for r in range(1, ws.max_row + 1) if ws.cell(row=r, column=2).value == "reductions.sales")
    ws.cell(row=row, column=6).value = 790  # FY2025 column
    buf = io.BytesIO()
    wb.save(buf)
    vals = _recalc(buf.getvalue())
    status_row = next(r for r in range(1, ws.max_row + 1) if ws.cell(row=r, column=1).value == "Column status")
    assert vals[("ROLLFORWARD", f"F{status_row}")] == "BREAK"


def test_memo_is_one_page_with_key_figures(review):
    from pypdf import PdfReader

    pdf = render("memo.pdf", review)[0]
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == 1
    text = reader.pages[0].extract_text()
    for needle in ("4,673", "3,926", "+1,024", "+1,281", "+257", "0001628280-26-008131", "0000019617-25-000270", "116", "124",
                   "34 of 34 controls pass", "REQUIRES FURTHER EVIDENCE", "Interpretation (analyst"):
        assert needle in text, needle


def test_exports_refuse_test_mode(loaded):
    from filingtrace.pipeline import run_scenario

    r = run_scenario("rollforward-break", list(loaded))
    for name in ("facts.csv", "manifest.json", "tieout.xlsx", "memo.pdf"):
        with pytest.raises(ExportRefusedForTestData):
            render(name, r)
