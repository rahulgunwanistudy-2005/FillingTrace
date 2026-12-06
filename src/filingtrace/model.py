"""Normalized fact model.

A fact key is ``issuer|scope|measure|period|units|vintage``. The vintage is the SEC accession
number of the filing that published the value, so FY2024 as published in the 2024 10-K and
FY2024 as re-published in the 2025 10-K are two different facts that can be compared.

Reported facts carry the value exactly as printed (reductions as positive magnitudes, net
change with its printed sign). Anything computed lives in the engine output, never here.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Locator:
    source_id: str
    accession: str
    document: str
    source_url: str
    table_title: str
    section_heading: str
    scope_sentence: str
    table_char_start: int  # offset of "<table" in the original document
    row_index: int | None
    row_label: str
    column_index: int | None
    column_label: str
    cell_char_start: int | None  # offset of "<td" of the value cell in the original document
    cell_char_end: int | None
    printed_page: int | None
    page_footer: str


@dataclass(frozen=True)
class Fact:
    key: str
    issuer: str
    cik: str
    scope: str
    table: str
    measure: str
    label: str
    role: str
    period: str
    period_type: str
    period_start: str | None
    period_end: str
    units: str
    vintage: str
    filing_fiscal_year: int
    status: str
    value: int | None
    raw_text: str
    locator: Locator

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def usable(self) -> bool:
        return self.value is not None


def fact_key(issuer: str, scope: str, measure: str, period: str, units: str, vintage: str) -> str:
    return "|".join([issuer, scope, measure, period, units, vintage])


def period_id(period_type: str, year: int) -> tuple[str, str | None, str]:
    if period_type == "duration":
        return f"FY{year}", f"{year}-01-01", f"{year}-12-31"
    return f"{year}-12-31", None, f"{year}-12-31"
