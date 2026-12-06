"""Render a captured source region with the cited cell highlighted (no remote content)."""

from __future__ import annotations

import html as htmlmod

from .pipeline import LoadedSource

STYLE = """
body{margin:0;padding:14px 16px 24px;background:#fffdf8;color:#1f1d1a;font:13px/1.45 'IBM Plex Sans',system-ui,sans-serif}
.ft-meta{font:11px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;color:#5e574d;border-bottom:1px solid #d8d0c2;padding-bottom:8px;margin-bottom:10px}
.ft-test{background:#9c3b2b;color:#fff;padding:6px 10px;font:600 12px system-ui;margin:-14px -16px 12px}
.ft-src{zoom:1.15}
td.ft-hit{outline:3px solid #3d6660 !important;outline-offset:-2px;background:#fff1bf !important}
td.ft-hit span{font-weight:700 !important}
"""


def _region(text: str, table_start: int) -> tuple[int, int]:
    """Scope paragraph before the table through the page footer after it (local offsets)."""
    intro = text.rfind("The following table presents", 0, table_start)
    start = text.rfind("<div", 0, intro if intro >= 0 else table_start)
    start = max(start, 0)
    table_end = text.find("</table>", table_start)
    footer = text.find("Form 10-K", table_end)
    end = text.find("</table>", footer) + len("</table>") if footer >= 0 else table_end + len("</table>")
    return start, end


def render_cell_view(ls: LoadedSource, fact: dict, test_label: str | None = None) -> str:
    loc = fact["locator"]
    base = ls.base_offset
    text = ls.text
    tstart = loc["table_char_start"] - base
    start, end = _region(text, tstart)
    region = text[start:end]
    if loc["cell_char_start"] is not None:
        cs = loc["cell_char_start"] - base - start
        if region[cs : cs + 3].lower() == "<td":
            region = region[:cs] + '<td id="ft-hit" class="ft-hit"' + region[cs + 3 :]
    meta = (
        f"{htmlmod.escape(fact['label'])} · {htmlmod.escape(fact['period'])} · value {htmlmod.escape(fact['raw_text'] or fact['status'])}<br>"
        f"accession {htmlmod.escape(fact['vintage'])} · {htmlmod.escape(loc['document'])} · printed page {loc['printed_page']}<br>"
        f"cell offset {loc['cell_char_start']}–{loc['cell_char_end']} · captured {htmlmod.escape(ls.capture)} bytes {ls.base_offset + start}–{ls.base_offset + end}"
    )
    banner = f'<div class="ft-test">{htmlmod.escape(test_label)}</div>' if test_label else ""
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Source cell</title>"
        f"<style>{STYLE}</style></head><body>{banner}<div class='ft-meta'>{meta}</div>"
        f"<div class='ft-src'>{region}</div></body></html>"
    )
