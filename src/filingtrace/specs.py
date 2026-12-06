"""Declarative identification specs for the two supported disclosure tables.

A spec describes how to *recognise* the table (title, scope sentence, period header, units)
and how to *map* its rows to canonical measures. Extraction refuses to guess: if zero or more
than one table satisfies every gate, it raises with per-candidate diagnostics.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RowSpec:
    measure: str
    label: str
    patterns: tuple[str, ...]
    role: str
    group: str | None = None  # row is only valid inside this group header
    required: bool = True


@dataclass(frozen=True)
class GroupSpec:
    group: str
    patterns: tuple[str, ...]


@dataclass(frozen=True)
class TableSpec:
    spec_id: str
    scope: str
    scope_label: str
    title_pattern: str
    scope_patterns: tuple[str, ...]
    exclude_patterns: tuple[str, ...]
    period_type: str  # duration | instant
    period_cue: str
    rows: tuple[RowSpec, ...]
    groups: tuple[GroupSpec, ...] = ()
    anchor_measures: tuple[str, ...] = ()
    extra_rows_allowed_in: tuple[str, ...] = ()
    extra_role: str = "reduction_component"
    context_chars: int = 700
    page_footer_pattern: str = r"(\d{1,4})\s+JPMorgan Chase & Co\./(\d{4}) Form 10-K"
    notes: tuple[str, ...] = field(default_factory=tuple)


NONACCRUAL_ACTIVITY = TableSpec(
    spec_id="consumer_nonaccrual_activity",
    scope="consumer-ex-card-nonaccrual-loans",
    scope_label="Consumer, excluding credit card, nonaccrual loans",
    title_pattern=r"^nonaccrual loan activity$",
    scope_patterns=(r"changes in consumer, excluding credit card, nonaccrual loans",),
    exclude_patterns=(r"wholesale", r"credit card loans"),
    period_type="duration",
    period_cue=r"year ended december 31",
    anchor_measures=("beginning_balance", "ending_balance"),
    groups=(GroupSpec("reductions", (r"^reductions$",)),),
    extra_rows_allowed_in=("reductions",),
    rows=(
        RowSpec("beginning_balance", "Beginning balance", (r"^beginning balance$",), "opening"),
        RowSpec("additions", "Additions", (r"^additions$",), "addition"),
        RowSpec(
            "reductions.principal_payments_and_other",
            "Principal payments and other",
            (r"^principal payments and other$",),
            "reduction_component",
            group="reductions",
        ),
        RowSpec("reductions.sales", "Sales", (r"^sales$",), "reduction_component", group="reductions"),
        RowSpec("reductions.charge_offs", "Charge-offs", (r"^charge-offs?$",), "reduction_component", group="reductions"),
        RowSpec(
            "reductions.returned_to_performing",
            "Returned to performing status",
            (r"^returned to performing status$",),
            "reduction_component",
            group="reductions",
        ),
        RowSpec(
            "reductions.foreclosures_and_other_liquidations",
            "Foreclosures and other liquidations",
            (r"^foreclosures and other liquidations$",),
            "reduction_component",
            group="reductions",
        ),
        RowSpec("reductions.total", "Total reductions", (r"^total reductions$",), "reduction_total"),
        RowSpec("net_change", "Net changes", (r"^net changes?$",), "net_change"),
        RowSpec("ending_balance", "Ending balance", (r"^ending balance$",), "closing"),
    ),
)

NONPERFORMING_ASSETS = TableSpec(
    spec_id="consumer_nonperforming_assets",
    scope="consumer-ex-card-nonperforming-assets",
    scope_label="Consumer, excluding credit card, nonperforming assets",
    title_pattern=r"^nonperforming assets$",
    scope_patterns=(r"about consumer, excluding credit card, nonperforming assets",),
    exclude_patterns=(r"wholesale",),
    period_type="instant",
    period_cue=r"december 31",
    anchor_measures=("nonaccrual.total",),
    groups=(
        GroupSpec("nonaccrual", (r"^nonaccrual loans$",)),
        GroupSpec("acquired", (r"^assets acquired in loan satisfactions$",)),
    ),
    rows=(
        RowSpec("nonaccrual.residential_real_estate", "Residential real estate", (r"^residential real estate$",), "composition", group="nonaccrual"),
        RowSpec("nonaccrual.auto_and_other", "Auto and other", (r"^auto and other$",), "composition", group="nonaccrual"),
        RowSpec("nonaccrual.total", "Total nonaccrual loans", (r"^total nonaccrual loans$",), "composition_total"),
        RowSpec("acquired.real_estate_owned", "Real estate owned", (r"^real estate owned$",), "other", group="acquired", required=False),
        RowSpec("acquired.other", "Other", (r"^other$",), "other", group="acquired", required=False),
        RowSpec("acquired.total", "Total assets acquired in loan satisfactions", (r"^total assets acquired in loan satisfactions$",), "other", required=False),
        RowSpec("nonperforming_assets.total", "Total nonperforming assets", (r"^total nonperforming assets$",), "other", required=False),
    ),
)

SPECS = {s.spec_id: s for s in (NONACCRUAL_ACTIVITY, NONPERFORMING_ASSETS)}


@dataclass(frozen=True)
class NarrativeSpec:
    claim_id: str
    pattern: str
    applies_to: str
    topic: str


NARRATIVES = (
    NarrativeSpec(
        claim_id="rre_nonaccrual_driver",
        pattern=r"Retained nonaccrual loans (?:increased|decreased)[^.]*\.",
        applies_to="nonaccrual.residential_real_estate",
        topic="Residential real estate: filing's stated driver of the change in retained nonaccrual loans",
    ),
)
