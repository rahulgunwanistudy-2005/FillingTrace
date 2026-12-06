from __future__ import annotations

import csv
import io

COLUMNS = [
    "fact_key", "issuer", "cik", "scope", "table", "measure", "label", "role", "period", "period_type",
    "period_start", "period_end", "units", "value", "value_status", "raw_text", "vintage_accession",
    "filing_fiscal_year", "source_url", "document", "table_title", "section_heading", "row_label",
    "column_label", "row_index", "column_index", "table_char_start", "cell_char_start", "cell_char_end",
    "printed_page", "excerpt_sha256", "original_sha256", "review_digest",
]


def facts_csv(review: dict) -> bytes:
    by_acc = {s["accession"]: s for s in review["sources"]}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for f in review["facts"]:
        loc = f["locator"]
        src = by_acc[f["vintage"]]
        w.writerow([
            f["key"], f["issuer"], f["cik"], f["scope"], f["table"], f["measure"], f["label"], f["role"], f["period"],
            f["period_type"], f["period_start"] or "", f["period_end"], f["units"],
            "" if f["value"] is None else f["value"], f["status"], f["raw_text"], f["vintage"], f["filing_fiscal_year"],
            loc["source_url"], loc["document"], loc["table_title"], loc["section_heading"], loc["row_label"],
            loc["column_label"], "" if loc["row_index"] is None else loc["row_index"],
            "" if loc["column_index"] is None else loc["column_index"], loc["table_char_start"],
            "" if loc["cell_char_start"] is None else loc["cell_char_start"],
            "" if loc["cell_char_end"] is None else loc["cell_char_end"],
            "" if loc["printed_page"] is None else loc["printed_page"],
            src["excerpt_sha256"], src["original_sha256"], review["digest"],
        ])
    return buf.getvalue().encode("utf-8")
