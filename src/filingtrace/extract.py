"""Deterministic identification and extraction of a disclosure table from filing HTML.

The extractor computes every fact from cell text in the document (or a byte-exact excerpt of
it). It never reads expected values, never falls back to a transcription, and refuses to pick
between candidates: zero or several qualifying tables is an error with diagnostics.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from .htmltables import Block, Cell, ParsedDocument, Table, parse_document
from .model import Fact, Locator, fact_key, period_id
from .specs import NARRATIVES, RowSpec, TableSpec
from .values import CellValue, normalize_text, parse_cell

_YEAR = re.compile(r"^((?:19|20)\d{2})(?:\s*\([a-z]\))?$")
_UNITS = re.compile(r"\(\s*in (millions|billions|thousands)(?: of dollars)?\s*\)", re.I)
_FOOTNOTE = re.compile(r"\s*\([a-z]\)\s*$")
UNIT_IDS = {"millions": "USD_millions", "billions": "USD_billions", "thousands": "USD_thousands"}


class ExtractionError(Exception):
    code = "extraction_error"

    def __init__(self, message: str, diagnostics: list[dict] | None = None):
        super().__init__(message)
        self.message = message
        self.diagnostics = diagnostics or []

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "diagnostics": self.diagnostics}


class TableNotFound(ExtractionError):
    code = "table_not_found"


class AmbiguousTable(ExtractionError):
    code = "ambiguous_table"


class PeriodMismatch(ExtractionError):
    code = "period_mismatch"


class UnsupportedSchema(ExtractionError):
    code = "unsupported_schema"


@dataclass(frozen=True)
class SourceContext:
    source_id: str
    accession: str
    document: str
    url: str
    issuer: str
    cik: str
    filing_fiscal_year: int
    expected_years: tuple[int, ...]
    base_offset: int = 0  # offset of the parsed text inside the original document


@dataclass
class Extraction:
    spec_id: str
    facts: list[Fact]
    units: str
    years: list[int]
    table_char_start: int
    diagnostics: list[dict] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)


def norm_label(text: str) -> str:
    t = normalize_text(text).lower()
    t = t.replace("–", "-").replace("—", "-").replace("‑", "-")
    t = _FOOTNOTE.sub("", t)
    t = t.rstrip(":").strip()
    return re.sub(r"\s+", " ", t)


def _title_of(table: Table) -> tuple[str, int | None]:
    for r, row in enumerate(table.rows[:3]):
        texts = [c.text for c in row if c.text]
        if len(texts) == 1 and not _YEAR.match(texts[0]):
            return texts[0], r
    return "", None


def _context_before(blocks: list[Block], table: Table, chars: int) -> str:
    out: list[str] = []
    total = 0
    for b in reversed(blocks[: table.block_index]):
        out.append(b.text)
        total += len(b.text)
        if total >= chars:
            break
    return " ".join(reversed(out))


def _scope_sentence(context: str, patterns: tuple[str, ...]) -> str:
    for p in patterns:
        m = re.search(p, context, re.I)
        if m:
            start = max(context.rfind(". ", 0, m.start()) + 2, 0)
            if start == 1:
                start = 0
            end = context.find(".", m.end())
            return context[start : end + 1 if end >= 0 else len(context)].strip()
    return ""


def _section_heading(blocks: list[Block], table: Table, scope_sentence: str) -> str:
    for b in reversed(blocks[: table.block_index]):
        if scope_sentence and scope_sentence[:40] in b.text:
            continue
        if len(b.text) <= 80 and not b.text.endswith("."):
            return b.text
    return ""


def _visible_text(fragment: str) -> str:
    fragment = re.sub(r"<[^>]*display\s*:\s*none[^>]*>.*?</[^>]+>", " ", fragment, flags=re.I | re.S)
    return normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", fragment)))


def find_page_footer(text: str, after: int, pattern: str, window: int = 40000) -> tuple[int | None, str]:
    """Printed page number from the first page footer after ``after``.

    Page footers in these filings are rendered as small two-cell tables
    ("116" | "JPMorgan Chase & Co./2025 Form 10-K"), so the search runs over visible text of the
    raw source following the table rather than over prose blocks.
    """
    m = re.search(pattern, _visible_text(text[after : after + window]))
    if m:
        return int(m.group(1)), m.group(0)
    return None, ""


def _is_currency(cell: Cell) -> bool:
    return cell.text.replace(" ", "") in {"$", "US$"}


@dataclass
class _Column:
    year: int
    text: str
    col: int
    col_end: int


def _match_row(label: str, spec: TableSpec, group: str | None) -> list[RowSpec]:
    hits = []
    for rs in spec.rows:
        if rs.group is not None and rs.group != group:
            continue
        if any(re.match(p, label) for p in rs.patterns):
            hits.append(rs)
    return hits


def _match_group(label: str, spec: TableSpec) -> str | None:
    for g in spec.groups:
        if any(re.match(p, label) for p in g.patterns):
            return g.group
    return None


def _evaluate_candidate(doc: ParsedDocument, table: Table, spec: TableSpec, ctx: SourceContext) -> dict:
    title, title_row = _title_of(table)
    ntitle = norm_label(title)
    context = _context_before(doc.blocks, table, spec.context_chars)
    scope_sentence = _scope_sentence(context, spec.scope_patterns)
    excluded = [p for p in spec.exclude_patterns if re.search(p, ntitle) or re.search(p, scope_sentence, re.I)]
    gates = {
        "title": bool(re.match(spec.title_pattern, ntitle)),
        "scope_cue": bool(scope_sentence),
        "not_excluded": not excluded,
    }
    # header / data split
    data_start = None
    for r, row in enumerate(table.rows):
        if r == title_row:
            continue
        lab = norm_label(row[0].text if row else "")
        if _match_group(lab, spec) or any(any(re.match(p, lab) for p in rs.patterns) for rs in spec.rows):
            data_start = r
            break
    columns: list[_Column] = []
    header_text = ""
    if data_start is not None:
        hdr_rows = [r for r in range(data_start) if r != title_row]
        header_text = " ".join(table.row_text(r) for r in hdr_rows).lower()
        for r in hdr_rows:
            for c in table.rows[r]:
                m = _YEAR.match(c.text)
                if m:
                    columns.append(_Column(int(m.group(1)), c.text, c.col, c.col_end))
    units_match = _UNITS.search(header_text) or _UNITS.search(norm_label(title)) or _UNITS.search(context[-300:])
    gates["period_header"] = bool(columns) and bool(re.search(spec.period_cue, header_text))
    gates["units"] = bool(units_match)
    present = set()
    if data_start is not None:
        group = None
        for row in table.rows[data_start:]:
            lab = norm_label(row[0].text if row else "")
            g = _match_group(lab, spec)
            if g:
                group = g
                continue
            for rs in _match_row(lab, spec, group):
                present.add(rs.measure)
                if rs.group is None:
                    group = None
    gates["anchor_rows"] = all(m in present for m in spec.anchor_measures)
    return {
        "table_char_start": ctx.base_offset + table.start,
        "title": title,
        "scope_sentence": scope_sentence,
        "excluded_by": excluded,
        "gates": gates,
        "accepted": all(gates.values()),
        "_title_row": title_row,
        "_data_start": data_start,
        "_columns": columns,
        "_units": UNIT_IDS[units_match.group(1).lower()] if units_match else None,
        "_table": table,
    }


def _public(c: dict) -> dict:
    return {k: v for k, v in c.items() if not k.startswith("_")}


def _considered(table: Table, spec: TableSpec) -> bool:
    core = spec.title_pattern.strip("^$")
    title, _ = _title_of(table)
    return bool(re.search(core, norm_label(title)))


def extract_table(doc: ParsedDocument | str, spec: TableSpec, ctx: SourceContext) -> Extraction:
    if isinstance(doc, str):
        doc = parse_document(doc)
    candidates = [_evaluate_candidate(doc, t, spec, ctx) for t in doc.tables if _considered(t, spec)]
    accepted = [c for c in candidates if c["accepted"]]
    report = [_public(c) for c in candidates]
    if not accepted:
        raise TableNotFound(
            f"No table satisfies every identification gate for '{spec.spec_id}' in {ctx.source_id} "
            f"({len(doc.tables)} tables scanned, {len(candidates)} title candidates).",
            report,
        )
    if len(accepted) > 1:
        raise AmbiguousTable(
            f"{len(accepted)} tables satisfy every gate for '{spec.spec_id}' in {ctx.source_id}; refusing to choose.",
            report,
        )
    cand = accepted[0]
    table: Table = cand["_table"]
    columns: list[_Column] = cand["_columns"]
    years = [c.year for c in columns]
    if len(set(years)) != len(years):
        raise UnsupportedSchema("Duplicate period columns in header.", [{"years": years}])
    if set(years) != set(ctx.expected_years):
        raise PeriodMismatch(
            f"Header periods {sorted(years, reverse=True)} do not match the pinned periods "
            f"{sorted(ctx.expected_years, reverse=True)} for {ctx.source_id}.",
            [{"found": years, "expected": list(ctx.expected_years)}],
        )
    title = cand["title"]
    scope_sentence = cand["scope_sentence"]
    heading = _section_heading(doc.blocks, table, scope_sentence)
    page, footer = find_page_footer(doc.text, table.end, spec.page_footer_pattern)
    units = cand["_units"]
    diagnostics: list[dict] = []
    if page is None:
        diagnostics.append({"level": "warning", "message": "No printed page footer found after the table."})

    first_value_col = min(c.col for c in columns)
    found: dict[str, tuple[RowSpec, int, str, dict[int, tuple[CellValue, Cell | None]]]] = {}
    extras: list[RowSpec] = []
    group: str | None = None
    for r in range(cand["_data_start"], len(table.rows)):
        row = table.rows[r]
        label_raw = normalize_text(" ".join(c.text for c in row if c.col < first_value_col and c.text))
        lab = norm_label(label_raw)
        values: dict[int, tuple[CellValue, Cell | None]] = {}
        for col in columns:
            overlapping = [c for c in row if c.col < col.col_end and c.col_end > col.col and c.col >= first_value_col]
            for c in overlapping:
                if c.text and not _is_currency(c) and (c.col < col.col or c.col_end > col.col_end):
                    # a value cell straddling two period columns cannot be assigned safely
                    if any(c.col < o.col_end and c.col_end > o.col for o in columns if o is not col):
                        raise UnsupportedSchema(
                            f"Value cell '{c.text}' in row '{label_raw}' spans more than one period column.",
                            [{"row": r, "cell_col": c.col, "colspan": c.colspan}],
                        )
            texts = [c for c in overlapping if c.text and not _is_currency(c)]
            raw = " ".join(c.text for c in texts)
            cv = parse_cell(raw)
            if len(texts) > 1 and cv.status == "unparseable":
                diagnostics.append({"level": "error", "message": f"Multiple value fragments in row '{label_raw}'", "row": r})
            anchor = texts[0] if texts else (max(overlapping, key=lambda c: c.colspan) if overlapping else None)
            values[col.year] = (cv, anchor)
        all_blank = all(v[0].status == "blank" for v in values.values())
        g = _match_group(lab, spec)
        if g and all_blank:
            group = g
            continue
        if not lab and all_blank:
            continue
        hits = _match_row(lab, spec, group)
        if len(hits) > 1:
            raise UnsupportedSchema(f"Row '{label_raw}' matches several measures.", [{"row": r, "measures": [h.measure for h in hits]}])
        if hits:
            rs = hits[0]
            if rs.measure in found:
                raise UnsupportedSchema(f"Measure '{rs.measure}' appears twice (rows {found[rs.measure][1]} and {r}).", [])
            found[rs.measure] = (rs, r, label_raw, values)
            if rs.group is None:
                group = None
            continue
        if group in spec.extra_rows_allowed_in and not all_blank:
            slug = re.sub(r"[^a-z0-9]+", "_", lab).strip("_")
            rs = RowSpec(f"{group}.other.{slug}", label_raw, (), spec.extra_role, group=group, required=False)
            extras.append(rs)
            found[rs.measure] = (rs, r, label_raw, values)
            diagnostics.append({"level": "warning", "message": f"Unrecognised component row '{label_raw}' kept as published and included in its group."})
            continue
        if all_blank:
            diagnostics.append({"level": "info", "message": f"Ignored label-only row '{label_raw}'."})
            continue
        raise UnsupportedSchema(
            f"Row '{label_raw}' carries values but is not part of the supported schema for '{spec.spec_id}'.",
            [{"row": r, "label": label_raw}],
        )

    for measure, (_, r, label_raw, values) in found.items():
        for year, (cv, _) in values.items():
            if cv.status == "unparseable":
                raise UnsupportedSchema(f"Unparseable value '{cv.raw}' in row '{label_raw}' for {year}.", [{"row": r, "year": year}])

    facts: list[Fact] = []
    for rs in list(spec.rows) + extras:
        entry = found.get(rs.measure)
        if entry is None and not rs.required:
            continue
        for col in columns:
            pid, pstart, pend = period_id(spec.period_type, col.year)
            key = fact_key("JPM", spec.scope, rs.measure, pid, units, ctx.accession)
            if entry is None:
                loc = Locator(
                    ctx.source_id, ctx.accession, ctx.document, ctx.url, title, heading, scope_sentence,
                    ctx.base_offset + table.start, None, rs.label, col.col, col.text, None, None, page, footer,
                )
                facts.append(Fact(key, "JPMorgan Chase & Co.", ctx.cik, spec.scope, spec.spec_id, rs.measure, rs.label, rs.role,
                                  pid, spec.period_type, pstart, pend, units, ctx.accession, ctx.filing_fiscal_year,
                                  "missing", None, "", loc))
                continue
            _, r, label_raw, values = entry
            cv, cell = values[col.year]
            loc = Locator(
                ctx.source_id, ctx.accession, ctx.document, ctx.url, title, heading, scope_sentence,
                ctx.base_offset + table.start, r, label_raw, col.col, col.text,
                (ctx.base_offset + cell.start) if cell else None,
                (ctx.base_offset + cell.end) if cell else None,
                page, footer,
            )
            facts.append(Fact(key, "JPMorgan Chase & Co.", ctx.cik, spec.scope, spec.spec_id, rs.measure, rs.label, rs.role,
                              pid, spec.period_type, pstart, pend, units, ctx.accession, ctx.filing_fiscal_year,
                              cv.status, cv.value, cv.raw, loc))
    return Extraction(spec.spec_id, facts, units, years, ctx.base_offset + table.start, diagnostics, report)


def extract_narratives(doc: ParsedDocument, ctx: SourceContext) -> list[dict]:
    out = []
    for ns in NARRATIVES:
        for b in doc.blocks:
            m = re.search(ns.pattern, b.text)
            if not m:
                continue
            page, footer = find_page_footer(doc.text, b.start, r"(\d{1,4})\s+JPMorgan Chase & Co\./(\d{4}) Form 10-K")
            out.append({
                "claim_id": ns.claim_id,
                "topic": ns.topic,
                "applies_to": ns.applies_to,
                "statement": m.group(0),
                "vintage": ctx.accession,
                "source_id": ctx.source_id,
                "document": ctx.document,
                "source_url": ctx.url,
                "block_char_start": ctx.base_offset + b.start,
                "printed_page": page,
                "page_footer": footer,
            })
            break
    return out
