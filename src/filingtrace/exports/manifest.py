from __future__ import annotations

import json

from .. import __version__


def manifest_json(review: dict) -> bytes:
    manifest = {
        "manifest_version": 1,
        "generator": f"filingtrace {__version__}",
        "digest": review["digest"],
        "digest_definition": "SHA-256 of canonical JSON over schema/extractor/engine versions, all normalized facts (with locators), check outcomes and cited source statements. Run metadata and capture route are excluded, so the excerpt route and the full-document route yield the same digest.",
        "versions": review["versions"],
        "data_label": review["data_label"],
        "units": "USD millions (published whole figures, stored as integers); ratios are exact fractions with a 6 dp decimal.",
        "fact_key_format": "issuer|scope|measure|period|units|vintage_accession",
        "value_rules": {
            "reported": "number as printed; parentheses or minus = negative",
            "zero": "explicit 0",
            "dash": "dash printed; treated as reported nil (0) and flagged",
            "blank": "empty cell; no value; dependent checks INCOMPLETE",
            "missing": "row absent; no value; dependent checks INCOMPLETE",
        },
        "sign_convention": "Reductions are published as positive magnitudes and subtracted exactly once in the roll-forward.",
        "sources": review["sources"],
        "controls": review["controls"],
        "check_counts": review["check_counts"],
        "checks": review["checks"],
        "facts": review["facts"],
        "derived": {
            "series": review["series"],
            "rollforwards": review["rollforwards"],
            "drivers": review["drivers"],
            "comparative": review["comparative"],
            "composition": review["composition"],
        },
        "source_statements": review["narratives"],
        "interpretation": review["interpretation"],
        "reproduce": [
            "pip install -e .",
            "filingtrace build            # offline, from the pinned excerpts",
            "filingtrace verify           # rebuild and compare to this digest",
            "filingtrace fetch --user-agent 'Name email@domain'   # optional: full originals from EDGAR",
            "filingtrace verify-excerpts  # prove each excerpt equals original[start:end]",
            "filingtrace build --from originals   # same digest from the full documents",
        ],
        "locating_a_cell": "Open source_url; the value cell begins at locator.cell_char_start characters into the primary document (ASCII, so also the byte offset). printed_page is the Form 10-K page from the page footer that follows the table.",
    }
    return (json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=False) + "\n").encode("utf-8")
