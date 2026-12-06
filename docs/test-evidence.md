# Test evidence

Recorded 2026-12-06 on an Apple M1 (8 GB) running macOS with Python 3.12.11 and Node 24. Reproduce every line with the command shown.

## Reproducibility

```
$ filingtrace verify
digest       2c9cfc8ddf6a4f7a64689a3f32b7ce13b58a58cf9ee13dedb0dce1e159c0f42f
pinned       2c9cfc8ddf6a4f7a64689a3f32b7ce13b58a58cf9ee13dedb0dce1e159c0f42f  -> MATCH
snapshot     data/snapshot/review.json -> IDENTICAL
golden table FY2023-FY2025 -> MATCH
checks       {'pass': 34, 'fail': 0, 'incomplete': 0, 'incomparable': 0}
```

- `filingtrace verify-excerpts` (with the originals fetched): both excerpts are byte-exact slices of the pinned originals.
- `filingtrace build --from originals`: the full SEC documents produce the **same digest** as the excerpts.
- `filingtrace pdf-crosscheck`: all 20 activity-table values per filing, and the printed pages (116 and 124), agree with the publisher PDFs.
- `filingtrace build` run twice: the second run reports `unchanged=True` (idempotent ingest).
- A clean non-editable install (`pip install .` into a fresh venv, run from `/`, with no cached originals) reproduces the same digest with `build && verify`. This is the same sequence the Dockerfile runs, and Render's build log shows it passing.

## Python suite: 83 passed (`pytest`)

| File | Tests | Covers |
|---|---:|---|
| `test_golden.py` | 13 | golden table, vintage rule, reductions line by line, sign handling, drivers, all controls pass, cross-vintage agreement, locators and printed pages, source statement, digest stability, pinned snapshot, originals = excerpts |
| `test_extraction.py` | 17 | synthetic good case, column reorder, multirow/whitespace/doubled CSS text, hidden-content suppression, ambiguous tables refused, wholesale table rejected, scope/period/units mismatches refused, truncated documents, unsupported rows, unknown components flagged, missing rows, blank ≠ zero, dash vs zero, sign errors not double-negated, two-title full filing |
| `test_ingest.py` | 11 | idempotent ingest, failed ingest keeps last good snapshot, test data refused by the store, corrupt excerpts rejected, offline build and API, fetch requires a declared UA, offline/blocked/hash-mismatch reported, cache hit makes no request, unknown imports rejected |
| `test_scenarios.py` | 5 | roll-forward break → arithmetic controls only; balanced drift → CV-1 only; the two use disjoint controls; units drift → incomparable; mutations never touch true sources |
| `test_exports.py` | 6 | CSV has every fact with its locator, manifest reproduces the digest, XLSX formulas recalculate to engine values (independent `formulas` engine), XLSX formulas flag a break when inputs change, memo is one page with the key figures, exports refuse test mode |
| `test_api.py` | 6 | review and health share the digest, fact lookup and evidence view, scenario labelled and exports refused (409), downloads, no endpoint accepts a remote URL, unknown fact → 404 |
| `test_values.py` | 2 | value parsing table; blank/dash/zero distinct |

The suite runs fully offline: `socket.connect`, `create_connection` and `getaddrinfo` are patched to fail.

## Negative scenarios (`filingtrace scenario all`)

```
== TEST DATA: Roll-forward break (FY2025 Sales 760 → 790)
   observed failing controls: ['RF-1', 'RF-2', 'RF-3']
   [FAIL] RF-1  962 + 790 + 643 + 1,200 + 194 = 3,789  vs reported 3,759
   [FAIL] RF-2  4,506 − 3,789 = +717  vs reported 747
   [FAIL] RF-3  3,926 + 4,506 − 3,789 = 4,643  vs reported 4,673
== TEST DATA: Balanced comparative drift (2025 filing's FY2024: Sales 803 → 833, Returned to performing 963 → 933)
   observed failing controls: ['CV-1']
   [FAIL] CV-1  8 match, 2 break, 0 incomparable, 0 missing of 10 rows
== TEST DATA: Units drift (2025 filing header restated '(in billions)')
   observed failing controls: []   non-pass: ['CT-1', 'CV-1', 'XT-1']  (incomparable, not converted)
Disjoint detection: roll-forward break ['RF-1', 'RF-2', 'RF-3'] vs balanced drift ['CV-1'] -> overlap none
```

## Browser suite: 12 passed (`cd web && npx playwright test`)

Projects: `desktop` (1440×900, Chromium) and `mobile` (Pixel 7 emulation).

1. **Cited number → source → download.**
   - Click the FY2025 ending balance on the brief.
   - The evidence pane (desktop aside, mobile dialog) shows accession `0001628280-26-008131` and printed page 116.
   - Inside the sandboxed frame, `td.ft-hit` contains `4,673`.
   - The Evidence page shows the same source identity.
   - The CSV, manifest, memo and XLSX downloads each contain `4673`.
2. **Test mode.**
   - Selecting a scenario shows the TEST DATA banner and the failing rows next to the conflicting values.
   - The export section is replaced by "Exports are disabled in test mode".
   - The export endpoint returns 409.
3. **Visual capture.** Each of the four views is captured on both projects in [`screenshots/`](screenshots/). The cited-cell frame gets a separate capture (`evidence-frame-*.png`), because full-page captures do not paint off-viewport iframes.

## Benchmark (`filingtrace bench --runs 20 --write` → [`benchmark.json`](benchmark.json))

Hardware: Apple M1, 8 GB, macOS (arm64), Python 3.12.11.

| Path | Median | Min / max |
|---|---:|---:|
| Cold extraction + engine, pinned excerpts (2 × ~40 KB) | 10.1 ms | 10.1 / 16.9 ms |
| Cold extraction + engine, full originals (25.8 MB) | 1,952 ms | 1,941 / 1,989 ms |
| HTML parse only, full originals | 2,007 ms | 1,937 / 2,049 ms |
| Warm cached `/api/review` | 6.8 ms | 6.7 / 6.9 ms |
| Warm fact lookup `/api/facts/{key}` | 2.8 ms | 2.5 / 15.1 ms |

Parsing the 13 MB documents dominates the cold path. This is why the app ships byte-exact excerpts: they keep the digest identical and run about 190× faster.

## Visual QA

The memo PDF was rendered to PNG and checked as one page. Desktop and mobile screenshots were reviewed for all four views. Fixes made during QA:

- the evidence pane was hidden on desktop by CSS cascade order
- the digest overflowed on mobile; it now wraps
- the Playwright alert locator was ambiguous because Next's route announcer also has `role="alert"`
