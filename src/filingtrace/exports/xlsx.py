"""Excel tie-out workbook with live formulas.

Reported values are typed in as constants (each traceable to a fact key and source URL);
every recomputation, variance and status is an Excel formula over those constants, so the
reviewer can audit the arithmetic in Excel itself. ``tests/test_exports.py`` recalculates the
workbook with an independent formula engine and compares every formula cell to the Python
engine.
"""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

NUM = '#,##0;(#,##0);"–"'
INK = "1F1D1A"
ACCENT = "3D6660"
PAPER = "F6F2EA"
RULE = Side(style="thin", color="9A9183")
BOLD = Font(bold=True, color=INK)
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor=ACCENT)
SUB_FILL = PatternFill("solid", fgColor=PAPER)


def _accession_label(review: dict, acc: str) -> str:
    s = next(s for s in review["sources"] if s["accession"] == acc)
    return f"FY{s['fiscal_year']} 10-K"


def _header(ws: Worksheet, row: int, values: list[str]) -> None:
    for i, v in enumerate(values, start=1):
        c = ws.cell(row=row, column=i, value=v)
        c.font = HEAD
        c.fill = HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")


def _rollforward_sheet(wb: Workbook, review: dict) -> dict:
    ws = wb.create_sheet("Rollforward")
    rfs = review["rollforwards"]
    comp_measures: list[tuple[str, str]] = []
    for rf in rfs:
        for c in rf["components"]:
            if c["measure"] not in [m for m, _ in comp_measures]:
                comp_measures.append((c["measure"], c["label"]))
    ws["A1"] = "Consumer, excluding credit card, nonaccrual loan activity — tie-out"
    ws["A1"].font = Font(bold=True, size=13, color=INK)
    ws["A2"] = "Units: USD millions. Reported values are constants from the filings; grey rows are Excel formulas."
    _header(ws, 4, ["Line item", "Measure"] + [f"{rf['period']}\n({_accession_label(review, rf['vintage'])})" for rf in rfs])
    ws.row_dimensions[4].height = 32

    layout: list[tuple[str, str, str]] = [("beginning_balance", "Beginning balance", "opening"), ("additions", "Additions", "additions")]
    layout += [(m, f"  {lab}", "component") for m, lab in comp_measures]
    layout += [("reductions.total", "Total reductions (reported)", "reductions_reported"),
               ("net_change", "Net changes (reported)", "net_change_reported"),
               ("ending_balance", "Ending balance (reported)", "closing_reported")]
    rows: dict[str, int] = {}
    r = 5
    for measure, label, _ in layout:
        rows[measure] = r
        ws.cell(row=r, column=1, value=label)
        ws.cell(row=r, column=2, value=measure)
        r += 1
    ws.cell(row=5 + 2, column=1).value  # noqa: B018 (keeps layout explicit)
    first_comp = rows[comp_measures[0][0]]
    last_comp = rows[comp_measures[-1][0]]

    r += 1
    ws.cell(row=r, column=1, value="Recomputed").font = BOLD
    rec = {"reductions": r + 1, "net_change": r + 2, "closing": r + 3}
    ws.cell(row=rec["reductions"], column=1, value="Total reductions (recomputed: sum of detail)")
    ws.cell(row=rec["net_change"], column=1, value="Net change (recomputed: additions − reductions)")
    ws.cell(row=rec["closing"], column=1, value="Ending balance (recomputed: opening + net change)")
    r = rec["closing"] + 2
    ws.cell(row=r, column=1, value="Variance (recomputed − reported)").font = BOLD
    var = {"RF-1": r + 1, "RF-2": r + 2, "RF-3": r + 3, "status": r + 4}
    ws.cell(row=var["RF-1"], column=1, value="RF-1 Reductions subtotal")
    ws.cell(row=var["RF-2"], column=1, value="RF-2 Net change")
    ws.cell(row=var["RF-3"], column=1, value="RF-3 Ending balance")
    ws.cell(row=var["status"], column=1, value="Column status").font = BOLD
    ct_row = var["status"] + 2
    ws.cell(row=ct_row, column=1, value="CT-1 Opening − prior ending (same filing)")
    xct_row = ct_row + 1
    ws.cell(row=xct_row, column=1, value="CT-1 Opening − prior ending (earlier filing)")
    src_row = xct_row + 2
    ws.cell(row=src_row, column=1, value="Accession").font = BOLD
    ws.cell(row=src_row + 1, column=1, value="Source URL").font = BOLD
    ws.cell(row=src_row + 2, column=1, value="Printed 10-K page").font = BOLD

    cells: dict[tuple[str, str], str] = {}
    for i, rf in enumerate(rfs):
        col = 3 + i
        L = get_column_letter(col)
        vals = {"beginning_balance": rf["opening"], "additions": rf["additions"], "reductions.total": rf["reductions_reported"],
                "net_change": rf["net_change_reported"], "ending_balance": rf["closing_reported"]}
        for c in rf["components"]:
            vals[c["measure"]] = c
        for measure, row in rows.items():
            fv = vals.get(measure)
            cell = ws.cell(row=row, column=col, value=None if (fv is None or fv["value"] is None) else fv["value"])
            cell.number_format = NUM
            if fv is not None:
                cells[(rf["vintage"] + "|" + rf["period"], measure)] = f"{L}{row}"
        f = {
            rec["reductions"]: f"=SUM({L}{first_comp}:{L}{last_comp})",
            rec["net_change"]: f"={L}{rows['additions']}-{L}{rec['reductions']}",
            rec["closing"]: f"={L}{rows['beginning_balance']}+{L}{rec['net_change']}",
            var["RF-1"]: f"={L}{rec['reductions']}-{L}{rows['reductions.total']}",
            var["RF-2"]: f"={L}{rec['net_change']}-{L}{rows['net_change']}",
            var["RF-3"]: f"={L}{rec['closing']}-{L}{rows['ending_balance']}",
            var["status"]: f'=IF(AND({L}{var["RF-1"]}=0,{L}{var["RF-2"]}=0,{L}{var["RF-3"]}=0),"TIES","BREAK")',
        }
        for row, formula in f.items():
            c = ws.cell(row=row, column=col, value=formula)
            c.number_format = NUM
            c.fill = SUB_FILL
        cells[(rf["vintage"] + "|" + rf["period"], "recomputed.reductions")] = f"{L}{rec['reductions']}"
        cells[(rf["vintage"] + "|" + rf["period"], "recomputed.net_change")] = f"{L}{rec['net_change']}"
        cells[(rf["vintage"] + "|" + rf["period"], "recomputed.closing")] = f"{L}{rec['closing']}"
        # continuity
        prev_same = next((j for j, o in enumerate(rfs) if o["vintage"] == rf["vintage"] and o["period"] == f"FY{int(rf['period'][2:]) - 1}"), None)
        if prev_same is not None:
            P = get_column_letter(3 + prev_same)
            c = ws.cell(row=ct_row, column=col, value=f"={L}{rows['beginning_balance']}-{P}{rows['ending_balance']}")
            c.number_format = NUM
            c.fill = SUB_FILL
        prev_other = next((j for j, o in enumerate(rfs) if o["vintage"] != rf["vintage"] and o["period"] == f"FY{int(rf['period'][2:]) - 1}"
                           and not any(x["vintage"] == o["vintage"] and x["period"] == rf["period"] for x in rfs)), None)
        if prev_other is not None:
            P = get_column_letter(3 + prev_other)
            c = ws.cell(row=xct_row, column=col, value=f"={L}{rows['beginning_balance']}-{P}{rows['ending_balance']}")
            c.number_format = NUM
            c.fill = SUB_FILL
        src = next(s for s in review["sources"] if s["accession"] == rf["vintage"])
        ws.cell(row=src_row, column=col, value=rf["vintage"])
        link = ws.cell(row=src_row + 1, column=col, value=src["url"])
        link.hyperlink = src["url"]
        link.font = Font(color=ACCENT, underline="single")
        page = rf["closing_reported"] and next((fa["locator"]["printed_page"] for fa in review["facts"] if fa["key"] == rf["closing_reported"]["key"]), None)
        ws.cell(row=src_row + 2, column=col, value=page)
        ws.column_dimensions[L].width = 17
    for row in (rows["reductions.total"], rows["ending_balance"], rec["closing"]):
        for col in range(1, 3 + len(rfs)):
            ws.cell(row=row, column=col).border = Border(top=RULE)
    ws.column_dimensions["A"].width = 50
    ws.column_dimensions["B"].width = 44
    ws.freeze_panes = "C5"
    return {"cells": cells, "rows": rows, "rec": rec, "var": var}


def _comparative_sheet(wb: Workbook, review: dict, rf_layout: dict) -> None:
    comp = review["comparative"]
    ws = wb.create_sheet("Comparative")
    ws["A1"] = f"{comp['period']} as published in two filings (USD millions)"
    ws["A1"].font = Font(bold=True, size=13, color=INK)
    ws["A2"] = "A difference prompts review of the later filing's explanation; it does not by itself establish a restatement."
    _header(ws, 4, ["Line item", f"Original: {_accession_label(review, comp['original_vintage'])}\n{comp['original_vintage']}",
                    f"Comparative: {_accession_label(review, comp['comparative_vintage'])}\n{comp['comparative_vintage']}",
                    "Difference (comparative − original)", "Status", "Original fact key", "Comparative fact key"])
    ws.row_dimensions[4].height = 44
    cells = rf_layout["cells"]
    for i, row in enumerate(comp["rows"]):
        r = 5 + i
        ws.cell(row=r, column=1, value=row["label"])
        lo = cells.get((comp["original_vintage"] + "|" + comp["period"], row["measure"]))
        co = cells.get((comp["comparative_vintage"] + "|" + comp["period"], row["measure"]))
        ws.cell(row=r, column=2, value=f"=Rollforward!{lo}" if lo else None).number_format = NUM
        ws.cell(row=r, column=3, value=f"=Rollforward!{co}" if co else None).number_format = NUM
        if lo and co and row["status"] in ("match", "break"):
            ws.cell(row=r, column=4, value=f"=C{r}-B{r}").number_format = NUM
            ws.cell(row=r, column=5, value=f'=IF(D{r}=0,"MATCH","BREAK")')
        else:
            ws.cell(row=r, column=5, value=row["status"].upper())
        ws.cell(row=r, column=6, value=row["original"]["key"] if row["original"] else "")
        ws.cell(row=r, column=7, value=row["comparative"]["key"] if row["comparative"] else "")
    n = len(comp["rows"])
    ws.cell(row=6 + n, column=1, value="Rows that break").font = BOLD
    ws.cell(row=6 + n, column=5, value=f'=COUNTIF(E5:E{4 + n},"BREAK")')
    ws.column_dimensions["A"].width = 38
    for L in "BCD":
        ws.column_dimensions[L].width = 24
    ws.column_dimensions["E"].width = 12
    ws.column_dimensions["F"].width = 70
    ws.column_dimensions["G"].width = 70


def _drivers_sheet(wb: Workbook, review: dict, rf_layout: dict) -> None:
    h = review["headline"]
    if not h or h.get("status") != "ok":
        return
    ws = wb.create_sheet("Drivers")
    cells = rf_layout["cells"]
    a = h["vintage"] + "|" + h["from"]
    b = h["vintage"] + "|" + h["to"]
    ws["A1"] = f"{h['to']} vs {h['from']} movement decomposition, both columns from {_accession_label(review, h['vintage'])} (USD millions)"
    ws["A1"].font = Font(bold=True, size=13, color=INK)
    _header(ws, 3, ["Driver", h["from"], h["to"], "Change", "Effect on net flow"])
    lines = [("Additions", "additions", 1)] + [(c["label"], c["measure"], -1) for c in h["components"]]
    r = 4
    for label, measure, sign in lines:
        ws.cell(row=r, column=1, value=label)
        ws.cell(row=r, column=2, value=f"=Rollforward!{cells[(a, measure)]}").number_format = NUM
        ws.cell(row=r, column=3, value=f"=Rollforward!{cells[(b, measure)]}").number_format = NUM
        ws.cell(row=r, column=4, value=f"=C{r}-B{r}").number_format = NUM
        ws.cell(row=r, column=5, value=f"=D{r}" if sign > 0 else f"=-D{r}").number_format = NUM
        r += 1
    last = r - 1
    ws.cell(row=r, column=1, value="Net-flow swing (sum of effects)").font = BOLD
    ws.cell(row=r, column=5, value=f"=SUM(E4:E{last})").number_format = NUM
    ws.cell(row=r + 1, column=1, value="Net change swing (recomputed columns)")
    ws.cell(row=r + 1, column=5, value=f"=Rollforward!{cells[(b, 'recomputed.net_change')]}-Rollforward!{cells[(a, 'recomputed.net_change')]}").number_format = NUM
    ws.cell(row=r + 2, column=1, value="Ending balance change")
    ws.cell(row=r + 2, column=5, value=f"=Rollforward!{cells[(b, 'ending_balance')]}-Rollforward!{cells[(a, 'ending_balance')]}").number_format = NUM
    ws.cell(row=r + 3, column=1, value="Identity check").font = BOLD
    ws.cell(row=r + 3, column=5, value=f'=IF(E{r}=E{r + 1},"HOLDS","BREAK")')
    ws.column_dimensions["A"].width = 40
    for L in "BCDE":
        ws.column_dimensions[L].width = 18


def _facts_sheet(wb: Workbook, review: dict) -> None:
    ws = wb.create_sheet("Facts")
    cols = ["fact_key", "measure", "label", "period", "units", "value", "status", "raw_text", "vintage", "printed_page", "row_label", "column_label", "cell_char_start", "source_url"]
    _header(ws, 1, cols)
    for i, f in enumerate(review["facts"], start=2):
        loc = f["locator"]
        vals = [f["key"], f["measure"], f["label"], f["period"], f["units"], f["value"], f["status"], f["raw_text"], f["vintage"],
                loc["printed_page"], loc["row_label"], loc["column_label"], loc["cell_char_start"], loc["source_url"]]
        for j, v in enumerate(vals, start=1):
            ws.cell(row=i, column=j, value=v)
        ws.cell(row=i, column=6).number_format = NUM
    ws.column_dimensions["A"].width = 80
    ws.freeze_panes = "A2"


def _readme_sheet(wb: Workbook, review: dict) -> None:
    ws = wb.active
    ws.title = "ReadMe"
    lines = [
        ("FilingTrace tie-out workbook", True),
        ("JPMorgan Chase & Co. — consumer, excluding credit card, nonaccrual loan activity, FY2023–FY2025", False),
        ("Independent portfolio work based on publicly filed SEC documents. Not affiliated with or endorsed by the issuer.", False),
        ("", False),
        (f"Review digest: {review['digest']}", False),
        (f"Versions: {review['versions']['schema']} / {review['versions']['extractor']} / {review['versions']['engine']}", False),
        (f"Data label: {review['data_label']}", False),
        ("Units: USD millions. Reported values are typed constants; recomputations, variances and statuses are live formulas.", False),
        ("Reductions are entered as published (positive magnitudes) and subtracted once in the recomputation.", False),
        ("", False),
        ("Sources", True),
    ]
    for s in review["sources"]:
        lines.append((f"{s['form']} FY{s['fiscal_year']} — accession {s['accession']} — filed {s['filing_date']} — {s['url']}", False))
        lines.append((f"   primary document SHA-256 {s['original_sha256']}; excerpt bytes {s['excerpt_range'][0]}–{s['excerpt_range'][1]} SHA-256 {s['excerpt_sha256']}", False))
    lines += [("", False), ("Check outcomes (engine)", True)]
    cc = review["check_counts"]
    lines.append((f"pass {cc['pass']} · fail {cc['fail']} · incomplete {cc['incomplete']} · incomparable {cc['incomparable']}", False))
    lines += [("", False), ("Sheets: Rollforward (tie-out), Comparative (FY2024 across filings), Drivers (YoY), Facts (normalized).", False)]
    for i, (text, bold) in enumerate(lines, start=1):
        c = ws.cell(row=i, column=1, value=text)
        if bold:
            c.font = Font(bold=True, size=12 if i == 1 else 11, color=INK)
    ws.column_dimensions["A"].width = 140


def tieout_xlsx(review: dict) -> bytes:
    wb = Workbook()
    _readme_sheet(wb, review)
    layout = _rollforward_sheet(wb, review)
    if review.get("comparative"):
        _comparative_sheet(wb, review, layout)
    _drivers_sheet(wb, review, layout)
    _facts_sheet(wb, review)
    wb.calculation.fullCalcOnLoad = True
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
