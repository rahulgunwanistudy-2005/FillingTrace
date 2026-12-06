"""Exports generated from a true-source review. Test-mode reviews are refused."""

from __future__ import annotations

from pathlib import Path

from ..sources import VAR_DIR, atomic_write_bytes
from .csvx import facts_csv
from .manifest import manifest_json
from .memo import memo_pdf
from .xlsx import tieout_xlsx

EXPORTS = {
    "facts.csv": ("text/csv; charset=utf-8", facts_csv),
    "manifest.json": ("application/json", manifest_json),
    "tieout.xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", tieout_xlsx),
    "memo.pdf": ("application/pdf", memo_pdf),
}


class ExportRefusedForTestData(Exception):
    pass


def render(name: str, review: dict) -> tuple[bytes, str]:
    if review.get("test_mode"):
        raise ExportRefusedForTestData("Exports are generated from true-source data only; test-mode results are never exported.")
    media, fn = EXPORTS[name]
    return fn(review), media


def write_all(review: dict, out_dir: Path | None = None) -> dict[str, str]:
    out = Path(out_dir) if out_dir else VAR_DIR / "exports" / review["digest"][:16]
    written = {}
    for name in EXPORTS:
        data, _ = render(name, review)
        atomic_write_bytes(out / name, data)
        written[name] = str(out / name)
    return written
