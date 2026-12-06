from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Isolate runtime state (SQLite read model, exports) from the developer's var/ directory.
_TMP_VAR = Path(tempfile.mkdtemp(prefix="filingtrace-test-var-"))
os.environ.setdefault("FILINGTRACE_VAR", str(_TMP_VAR))
os.environ.setdefault("FILINGTRACE_CACHE", str(Path(__file__).resolve().parents[1] / "var" / "cache"))

ROOT = Path(__file__).resolve().parents[1]
REAL_ORIGINALS = ROOT / "var" / "cache" / "originals"

# Golden values: transcribed by hand from the filings (FY2025 10-K p.116; FY2024 10-K p.124)
# and independent of the parser. USD millions.
GOLDEN = {
    "FY2023": {"opening": 4325, "additions": 2894, "reductions": 3016, "net": -122, "closing": 4203},
    "FY2024": {"opening": 4203, "additions": 3225, "reductions": 3502, "net": -277, "closing": 3926},
    "FY2025": {"opening": 3926, "additions": 4506, "reductions": 3759, "net": 747, "closing": 4673},
}
GOLDEN_COMPONENTS = {
    # (vintage fiscal year, period): principal & other, sales, charge-offs, returned to performing, foreclosures
    (2025, "FY2025"): (962, 760, 643, 1200, 194),
    (2025, "FY2024"): (894, 803, 665, 963, 177),
    (2024, "FY2024"): (894, 803, 665, 963, 177),
    (2024, "FY2023"): (1030, 276, 472, 1052, 186),
}
ACC_2025 = "0001628280-26-008131"
ACC_2024 = "0000019617-25-000270"


@pytest.fixture(scope="session")
def loaded():
    from filingtrace.pipeline import load_sources

    return load_sources("excerpt")


@pytest.fixture(scope="session")
def review(loaded):
    from filingtrace.pipeline import run

    return run(loaded)


def originals_available() -> bool:
    return all((REAL_ORIGINALS / acc).exists() for acc in (ACC_2025, ACC_2024))


def make_table_html(
    years=(2025, 2024),
    rows=None,
    *,
    scope="The following table presents changes in consumer, excluding credit card, nonaccrual loans for the years ended December 31, 2025 and 2024.",
    title="Nonaccrual loan activity",
    units="(in millions)",
    multirow_header=False,
    hidden_duplicates=False,
    noisy_markup=False,
    footer="116 JPMorgan Chase & Co./2025 Form 10-K",
) -> str:
    """Independent generator of SEC-style roll-forward tables for robustness tests."""
    default = {
        2025: {"Beginning balance": "3,926", "Additions:": "4,506", "Principal payments and other": "962", "Sales": "760",
               "Charge-offs": "643", "Returned to performing status": "1,200", "Foreclosures and other liquidations": "194",
               "Total reductions": "3,759", "Net changes": "747", "Ending balance": "4,673"},
        2024: {"Beginning balance": "4,203", "Additions:": "3,225", "Principal payments and other": "894", "Sales": "803",
               "Charge-offs": "665", "Returned to performing status": "963", "Foreclosures and other liquidations": "177",
               "Total reductions": "3,502", "Net changes": "(277)", "Ending balance": "3,926"},
    }
    rows = rows or ["Beginning balance", "Additions:", "Reductions:", "Principal payments and other", "Sales", "Charge-offs",
                    "Returned to performing status", "Foreclosures and other liquidations", "Total reductions", "Net changes", "Ending balance"]
    values = default

    def span(t):
        inner = f"<span style='font-weight:400'>{t}</span>"
        if noisy_markup:
            inner = f"\n  <span>\n {t} </span>&#160;<b></b>"
        if hidden_duplicates:
            inner += f"<span style='display:none'>{t}</span>"
        return inner

    h = [f"<div><span>{scope}</span></div><div>"]
    h.append("<table>")
    h.append(f"<tr><td colspan='3'>{span(title)}</td><td colspan='6'/></tr>")
    if multirow_header:
        h.append(f"<tr><td colspan='3'>{span('Year ended December 31,')}</td><td colspan='6'/></tr>")
        h.append(f"<tr><td colspan='3'>{span(units)}</td>" + "".join(f"<td colspan='3'>{span(str(y))}</td>" for y in years) + "</tr>")
    else:
        h.append(f"<tr><td colspan='3'><div>{span('Year ended December 31,')}</div><div>{span(units)}</div></td>"
                 + "".join(f"<td colspan='3'>{span(str(y))}</td>" for y in years) + "</tr>")
    for label in rows:
        cells = f"<td colspan='3'>{span(label)}</td>"
        for y in years:
            v = values.get(y, {}).get(label)
            if v is None:
                cells += "<td colspan='3'/>"
            elif label in ("Beginning balance", "Ending balance"):
                cells += f"<td>{span('$')}</td><td>{span(v)}</td><td/>"
            else:
                cells += f"<td colspan='2'>{span(v)}</td><td/>"
        h.append(f"<tr>{cells}</tr>")
    h.append("</table></div>")
    n, rest = footer.split(" ", 1)
    h.append(f"<div><table><tr><td colspan='3'><div><span>{n}</span></div></td><td colspan='3'/><td colspan='3'><span>{rest.replace('&', '&amp;')}</span></td></tr></table></div>")
    return "".join(h)


def ctx(years=(2025, 2024), accession=ACC_2025, fy=2025):
    from filingtrace.extract import SourceContext

    return SourceContext("synthetic", accession, "synthetic.htm", "https://example.invalid/synthetic.htm",
                         "JPMorgan Chase & Co.", "0000019617", fy, tuple(years))
