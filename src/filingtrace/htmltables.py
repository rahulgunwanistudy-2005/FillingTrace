"""Deterministic, dependency-free HTML reader for filing documents.

Produces two things from an (X)HTML filing or a byte-exact excerpt of one:

* ``tables``: every ``<table>`` as a grid of cells with colspan-aware column positions and
  character offsets of each cell in the source text, so a value can be found again even when
  the document has no stable row anchor.
* ``blocks``: the visible prose outside tables, in document order, used for scope cues,
  section headings and page footers.

Hidden content (``display:none``, ``visibility:hidden``, the ``hidden`` attribute, inline XBRL
``ix:header``/``ix:hidden``, ``script``/``style``) is suppressed. That is how CSS-duplicated
text, a common artefact in rendered filings, is prevented from doubling a value.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from .values import normalize_text

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BLOCK = {"div", "p", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr", "section", "article", "ul", "ol"}
ALWAYS_HIDDEN = {"script", "style", "head", "title", "ix:header", "ix:hidden"}
_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)


@dataclass
class Cell:
    row: int
    col: int
    colspan: int
    rowspan: int
    text: str
    start: int  # offset of "<td" in the parsed text
    end: int  # offset just after "</td>" (or the self-closing tag)
    header: bool = False

    @property
    def col_end(self) -> int:
        return self.col + self.colspan


@dataclass
class Table:
    index: int
    start: int
    end: int
    rows: list[list[Cell]] = field(default_factory=list)
    block_index: int = 0  # number of prose blocks that precede this table

    def row_text(self, r: int) -> str:
        return normalize_text(" ".join(c.text for c in self.rows[r] if c.text))


@dataclass
class Block:
    text: str
    start: int
    index: int


class _Reader(HTMLParser):
    def __init__(self, source: str):
        super().__init__(convert_charrefs=True)
        self.source = source
        self._line_starts = [0]
        for m in re.finditer("\n", source):
            self._line_starts.append(m.end())
        self.stack: list[tuple[str, bool]] = []
        self.tables: list[Table] = []
        self._tstack: list[dict] = []
        self.blocks: list[Block] = []
        self._buf: list[str] = []
        self._buf_start: int | None = None

    # -- helpers -------------------------------------------------------------
    def _offset(self) -> int:
        line, col = self.getpos()
        return self._line_starts[line - 1] + col

    @property
    def hidden(self) -> bool:
        return any(h for _, h in self.stack)

    def _flush_block(self) -> None:
        if self._buf:
            text = normalize_text("".join(self._buf))
            if text:
                self.blocks.append(Block(text, self._buf_start or 0, len(self.blocks)))
        self._buf = []
        self._buf_start = None

    # -- parser callbacks ----------------------------------------------------
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = {k.lower(): (v or "") for k, v in attrs}
        is_hidden = (
            tag in ALWAYS_HIDDEN
            or "hidden" in a
            or bool(_HIDDEN_STYLE.search(a.get("style", "")))
        )
        pos = self._offset()
        if tag in BLOCK and not self._tstack:
            self._flush_block()
        if tag == "table":
            self._tstack.append({"start": pos, "rows": [], "row": None, "cell": None, "occupied": {}})
        elif self._tstack and tag == "tr":
            t = self._tstack[-1]
            t["row"] = []
            t["rows"].append(t["row"])
        elif self._tstack and tag in {"td", "th"}:
            t = self._tstack[-1]
            if t["row"] is None:  # cell outside an explicit <tr>
                t["row"] = []
                t["rows"].append(t["row"])
            r = len(t["rows"]) - 1
            col = 0
            for c in t["row"]:
                col = max(col, c.col_end)
            while (r, col) in t["occupied"]:
                col += 1
            try:
                colspan = max(1, int(a.get("colspan", "1") or 1))
                rowspan = max(1, int(a.get("rowspan", "1") or 1))
            except ValueError:
                colspan, rowspan = 1, 1
            cell = Cell(r, col, colspan, rowspan, "", pos, pos, header=(tag == "th"))
            for dr in range(1, rowspan):
                for dc in range(colspan):
                    t["occupied"][(r + dr, col + dc)] = True
            t["row"].append(cell)
            t["cell"] = {"cell": cell, "parts": [], "depth": len(self.stack)}
        if tag not in VOID:
            self.stack.append((tag, is_hidden))

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self._close(tag, self._offset() + len(self.get_starttag_text() or ""))

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in VOID:
            return
        end = self.source.find(">", self._offset())
        self._close(tag, (end + 1) if end >= 0 else self._offset())

    def _close(self, tag: str, end_pos: int) -> None:
        # pop to the matching element (tolerates unclosed inline tags)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        else:
            return
        if self._tstack:
            t = self._tstack[-1]
            if tag in {"td", "th"} and t["cell"] is not None:
                cell = t["cell"]["cell"]
                cell.text = normalize_text("".join(t["cell"]["parts"]))
                cell.end = end_pos
                t["cell"] = None
            elif tag == "tr":
                t["row"] = None
            elif tag == "table":
                self._tstack.pop()
                if not self._tstack:  # only top-level tables are reported
                    rows = [r for r in t["rows"] if r]
                    for ri, row in enumerate(rows):
                        for c in row:
                            c.row = ri
                    self.tables.append(
                        Table(len(self.tables), t["start"], end_pos, rows, block_index=len(self.blocks))
                    )
        elif tag in BLOCK:
            self._flush_block()

    def handle_data(self, data):
        if self.hidden:
            return
        if self._tstack:
            t = self._tstack[-1]
            if t["cell"] is not None:
                t["cell"]["parts"].append(data)
            return
        if self._buf_start is None and data.strip():
            self._buf_start = self._offset()
        self._buf.append(data)

    def close(self):
        super().close()
        self._flush_block()


@dataclass
class ParsedDocument:
    text: str
    tables: list[Table]
    blocks: list[Block]


def parse_document(text: str) -> ParsedDocument:
    reader = _Reader(text)
    reader.feed(text)
    reader.close()
    return ParsedDocument(text, reader.tables, reader.blocks)
