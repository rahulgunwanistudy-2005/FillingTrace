"""Glue between sources, extraction and the engine. Also hosts the controlled test scenarios."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .engine import build_review
from .extract import SourceContext, extract_narratives, extract_table
from .htmltables import parse_document
from .sources import Source, read_excerpt, read_original, sources
from .specs import NONACCRUAL_ACTIVITY, NONPERFORMING_ASSETS

SPECS_IN_USE = (NONACCRUAL_ACTIVITY, NONPERFORMING_ASSETS)


@dataclass
class LoadedSource:
    source: Source
    text: str
    base_offset: int
    capture: str  # "excerpt" | "original"


def context_for(src: Source, base_offset: int) -> SourceContext:
    return SourceContext(
        source_id=src.source_id, accession=src.accession, document=src.primary_document, url=src.url,
        issuer=src.issuer, cik=src.cik, filing_fiscal_year=src.fiscal_year,
        expected_years=src.periods, base_offset=base_offset,
    )


def load_sources(mode: str = "excerpt", originals_dir: Path | None = None) -> list[LoadedSource]:
    out = []
    for src in sources():
        if mode == "original":
            out.append(LoadedSource(src, read_original(src, originals_dir), 0, "original"))
        else:
            text, base = read_excerpt(src)
            out.append(LoadedSource(src, text, base, "excerpt"))
    return out


def run(loaded: list[LoadedSource]) -> dict:
    facts, narratives, diagnostics, candidates = [], [], [], []
    for ls in loaded:
        doc = parse_document(ls.text)
        ctx = context_for(ls.source, ls.base_offset)
        for spec in SPECS_IN_USE:
            ex = extract_table(doc, spec, ctx)
            facts.extend(ex.facts)
            diagnostics.extend(dict(d, source_id=ls.source.source_id, spec=spec.spec_id) for d in ex.diagnostics)
            candidates.append({"source_id": ls.source.source_id, "spec": spec.spec_id, "tables_scanned": len(doc.tables), "candidates": ex.candidates})
        narratives.extend(extract_narratives(doc, ctx))
    review = build_review(facts, narratives)
    review["sources"] = [source_meta(ls) for ls in loaded]
    review["extraction"] = {"diagnostics": diagnostics, "identification": candidates}
    review["data_label"] = "true-source"
    review["test_mode"] = False
    return review


def source_meta(ls: LoadedSource) -> dict:
    s = ls.source
    return {
        "source_id": s.source_id, "issuer": s.issuer, "cik": s.cik, "form": s.form, "fiscal_year": s.fiscal_year,
        "periods": list(s.periods), "accession": s.accession, "filing_date": s.filing_date,
        "primary_document": s.primary_document, "url": s.url, "index_url": s.index_url,
        "original_sha256": s.original_sha256, "original_bytes": s.original_bytes,
        "excerpt_file": s.excerpt_file, "excerpt_range": [s.excerpt_start, s.excerpt_end], "excerpt_sha256": s.excerpt_sha256,
        "capture": ls.capture, "capture_method": s.excerpt_capture if ls.capture == "excerpt" else "full primary document from local cache (hash-verified)",
        "publisher_pdf": s.publisher_pdf, "role": s.raw.get("role", ""),
    }


# --------------------------------------------------------------------------------------------
# Controlled negative scenarios (TEST DATA ONLY; never written to true-source exports)
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Mutation:
    source_id: str
    measure: str
    period: str
    to: str
    spec_id: str = "consumer_nonaccrual_activity"


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    title: str
    purpose: str
    mutations: tuple[Mutation, ...] = ()
    replace_text: tuple[tuple[str, str, str, str], ...] = ()  # (source_id, anchor, old, new): first `old` after `anchor`
    expected_failing_controls: tuple[str, ...] = field(default_factory=tuple)


SCENARIOS = {
    s.scenario_id: s
    for s in (
        Scenario(
            "rollforward-break",
            "Roll-forward break (FY2025 Sales 760 → 790)",
            "One detailed reduction is altered so the FY2025 column no longer adds up. Only the arithmetic controls should fire; the FY2024 cross-vintage comparison is untouched.",
            (Mutation("jpm-10k-fy2025", "reductions.sales", "FY2025", "790"),),
            expected_failing_controls=("RF-1", "RF-2", "RF-3"),
        ),
        Scenario(
            "balanced-comparative-drift",
            "Balanced comparative drift (2025 filing's FY2024: Sales 803 → 833, Returned to performing 963 → 933)",
            "Two FY2024 lines in the later filing move by offsetting amounts, so that column still foots and rolls forward. Only the cross-vintage control can catch it.",
            (
                Mutation("jpm-10k-fy2025", "reductions.sales", "FY2024", "833"),
                Mutation("jpm-10k-fy2025", "reductions.returned_to_performing", "FY2024", "933"),
            ),
            expected_failing_controls=("CV-1",),
        ),
        Scenario(
            "units-drift",
            "Units drift (2025 filing header restated '(in billions)')",
            "The later filing's activity table declares different units. Values are not converted; overlap and cross-vintage continuity become incomparable.",
            replace_text=(("jpm-10k-fy2025", "changes in consumer, excluding credit card, nonaccrual loans", "(in millions)", "(in billions)"),),
            expected_failing_controls=(),
        ),
    )
}


def apply_mutations(loaded: list[LoadedSource], scenario: Scenario) -> list[LoadedSource]:
    """Return copies of the loaded sources with the scenario's cell edits applied in memory."""
    clean = run(loaded)
    by_id = {ls.source.source_id: ls for ls in loaded}
    texts = {sid: ls.text for sid, ls in by_id.items()}
    # apply from the end of each document backwards so earlier offsets stay valid
    edits: dict[str, list[tuple[int, int, str, str]]] = {}
    for m in scenario.mutations:
        src = by_id[m.source_id]
        fact = next(f for f in clean["facts"] if f["vintage"] == src.source.accession and f["measure"] == m.measure and f["period"] == m.period and f["table"] == m.spec_id)
        loc = fact["locator"]
        start, end = loc["cell_char_start"] - src.base_offset, loc["cell_char_end"] - src.base_offset
        edits.setdefault(m.source_id, []).append((start, end, fact["raw_text"], m.to))
    for sid, es in edits.items():
        t = texts[sid]
        for start, end, old, new in sorted(es, reverse=True):
            cell = t[start:end]
            pattern = re.compile(r"(?<=>)(\s*)" + re.escape(old) + r"(?=[<&\s])")
            cell2, n = pattern.subn(lambda mm: mm.group(1) + new, cell, count=1)
            if n != 1:
                raise ValueError(f"Mutation target '{old}' not found in cell")
            t = t[:start] + cell2 + t[end:]
        texts[sid] = t
    for sid, anchor, old, new in scenario.replace_text:
        t = texts[sid]
        a = t.find(anchor)
        i = t.find(old, a) if a >= 0 else -1
        if i < 0:
            raise ValueError("Header replacement target not found after anchor")
        texts[sid] = t[:i] + new + t[i + len(old):]
    return [LoadedSource(ls.source, texts[ls.source.source_id], ls.base_offset, ls.capture + "+mutated") for ls in loaded]


def run_scenario(scenario_id: str, loaded: list[LoadedSource] | None = None) -> dict:
    scenario = SCENARIOS[scenario_id]
    base = loaded or load_sources("excerpt")
    review = run(apply_mutations(base, scenario))
    failing = sorted({c["control"] for c in review["checks"] if c["status"] == "fail"})
    review["data_label"] = "TEST DATA — controlled mutation, not a filing"
    review["test_mode"] = True
    review["scenario"] = {
        "scenario_id": scenario.scenario_id,
        "title": scenario.title,
        "purpose": scenario.purpose,
        "mutations": [m.__dict__ for m in scenario.mutations] + [{"source_id": s, "header_edit": f"{old} → {new}"} for s, _, old, new in scenario.replace_text],
        "expected_failing_controls": list(scenario.expected_failing_controls),
        "observed_failing_controls": failing,
        "observed_non_pass": sorted({c["control"] for c in review["checks"] if c["status"] != "pass"}),
    }
    return review
