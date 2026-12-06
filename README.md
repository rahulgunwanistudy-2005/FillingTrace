# FilingTrace

**FilingTrace is an evidence-first review of one public credit-risk disclosure.** It covers JPMorgan Chase & Co.'s **consumer, excluding credit card, nonaccrual loan activity** for FY2023 to FY2025. Every number on screen opens the exact SEC filing cell it came from. Each cell carries its accession, printed page, row and column, byte offsets and document hash. Every export carries the same review digest.

The engine reads the SEC HTML primary documents deterministically: no OCR, no LLM, no hand-keyed figures. It normalizes each cell into a fact with a stable key. It recomputes the roll-forward, ties it to a second table on the same page, compares the FY2024 column across two filing vintages, and records the result of each control. One read model feeds four views and four exports.

| Year (USD m) | Opening | Additions | Reductions | Net change | Ending |
|---|---:|---:|---:|---:|---:|
| FY2023 | 4,325 | 2,894 | 3,016 | (122) | 4,203 |
| FY2024 | 4,203 | 3,225 | 3,502 | (277) | 3,926 |
| FY2025 | 3,926 | 4,506 | 3,759 | 747 | 4,673 |

The FY2025 net flow swung **+1,024**. That is additions **+1,281** less reductions **+257** (a −257 effect on net). The ending balance rose 747 (747/3926 = 19.0%). All 34 controls pass on the true sources. Review digest: `2c9cfc8ddf6a4f7a64689a3f32b7ce13b58a58cf9ee13dedb0dce1e159c0f42f`.

**Live:** https://filingtrace.onrender.com (Render, free plan; the first request after idle can take ~30–60 s to wake). The deployed `/api/health` reports the same digest, and the Render image build runs `filingtrace build && filingtrace verify`, so a deploy cannot go live if the figures drift.

> Independent portfolio project built on public SEC filings. Not affiliated with or endorsed by JPMorgan Chase & Co. or the SEC. Not investment advice.

---

## Quick start (offline, from the pinned excerpts)

Requires Python 3.12 and Node 20+ (Node only for the UI).

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/filingtrace build                # extract → engine → SQLite read model → exports (excerpt SHA-256 checked on read)
.venv/bin/filingtrace verify               # digest, snapshot and golden figures all match
.venv/bin/filingtrace review               # roll-forward and every control in the terminal
.venv/bin/filingtrace scenario all         # the two negative scenarios + units drift
.venv/bin/python -m pytest -q              # 83 tests
```

UI (Next.js static export served by the same FastAPI process):

```bash
(cd web && npm ci && npm run build)
.venv/bin/filingtrace serve --port 8765    # http://127.0.0.1:8765
(cd web && npx playwright install chromium && npx playwright test)   # 12 browser tests, desktop + mobile
```

Container (what Render runs; the image build fails unless `verify` passes):

```bash
docker build -t filingtrace . && docker run -p 10000:10000 filingtrace
```

## Real source ingestion

The repository ships **byte-exact excerpts** of the two primary documents: the cited narrative, both tables and the page footer, about 40 KB each. It does not ship the full 12–13 MB filings or the publisher PDFs. To reproduce from SEC.gov:

```bash
.venv/bin/filingtrace fetch --user-agent "Your Name you@example.org"   # or SEC_USER_AGENT=...
.venv/bin/filingtrace verify-excerpts                                  # shipped excerpts are byte-exact slices of the originals
.venv/bin/filingtrace build --from originals                           # must produce the same digest
.venv/bin/filingtrace pdf-crosscheck                                   # optional: needs the publisher PDFs in var/cache
```

- **Identity.** A declared `User-Agent` with a contact address is required by SEC's fair-access policy. No default identity is shipped.
- **Scope.** The host allowlist is `www.sec.gov`. Requests are sequential at one per second, two documents in total.
- **Cache.** Accessions are immutable. A cached original whose SHA-256 matches the register is never re-downloaded, and downloaded bytes that do not match the pinned hash are rejected (`hash_mismatch`).
- **Failures are transparent.** 403, 429, 5xx, timeouts and offline errors are reported with their status (`http_error`, `unavailable`, `refused`), and nothing is substituted. A failed ingest records a failed run and **keeps the last good snapshot**. Re-running a successful ingest is idempotent (`unchanged=True`).
- The public app never fetches remote content and exposes no endpoint that accepts a URL.

## Architecture

```
SEC primary HTML (pinned accession, SHA-256)
   └─ sources.py      byte-exact excerpt or full original, hash-verified on every read
      └─ htmltables.py  stdlib HTML parser → table grids (colspan/rowspan) with absolute char offsets;
                        hidden content (display:none, ix:header, ix:hidden, script/style) suppressed
         └─ extract.py   table selection gates → facts + diagnostics, or a typed refusal
            └─ engine.py   roll-forward recomputation, controls, comparative, drivers, digest
               └─ store.py   SQLite read model (runs, snapshots, facts); last-good-snapshot semantics
                  ├─ api.py      read-only FastAPI + static UI + sandboxed evidence view
                  └─ exports/    tieout.xlsx · facts.csv · manifest.json · memo.pdf
```

**Table selection is deterministic and explainable.** A candidate table must pass all of these gates:

- title `^nonaccrual loan activity$`
- the scope cue "changes in consumer, excluding credit card, nonaccrual loans"
- not a wholesale or credit card table
- a period header for both years
- an `(in millions)` units declaration
- all anchor rows present

Zero candidates raises `TableNotFound`, more than one raises `AmbiguousTable`, and a wrong year raises `PeriodMismatch`. An unknown row that carries values raises `UnsupportedSchema`. Each refusal carries diagnostics. The full FY2025 filing has two "Nonaccrual loan activity" tables (consumer and wholesale); only the consumer one passes.

**Fact key:** `issuer|scope|measure|period|units|vintage`, for example `JPM|consumer-ex-card-nonaccrual-loans|ending_balance|FY2025|USD_millions|0001628280-26-008131`.

**Value rules**

| Cell text | Stored value | Status | Effect |
|---|---|---|---|
| `4,673`, `(277)` | 4673, −277 | reported | parentheses → negative, sign source recorded |
| `0` | 0 | zero | explicit zero |
| `—` / `-` | 0 | dash | treated as zero, flagged as a dash |
| blank cell | null | blank | never coerced to zero; dependent checks become *incomplete* |
| row absent | null | missing | preserved as missing; checks *incomplete* |
| anything else | null | unparseable | extraction diagnostic |

Reductions are published as positive magnitudes. They are stored that way and subtracted exactly once.

**Series vintage rule:** FY2025 comes from the FY2025 10-K. FY2024 and FY2023 come from the FY2024 10-K, where they are first published. The FY2025 10-K's FY2024 column is used only as the comparative (version B).

## Controls (34 checks, all pass on true sources)

| Control | Test |
|---|---|
| RF-1 | Detailed reductions sum to the reported total reductions |
| RF-2 | Additions less detailed reductions equal the reported net change |
| RF-3 | Opening + additions − detailed reductions equal the reported ending balance |
| RF-4 | Flows are non-negative magnitudes (sign convention) |
| RF-5 | Every required line is present with a usable value |
| CT-1 | Opening equals the prior period's ending, within a vintage and across vintages |
| CV-1 | The FY2024 line items agree across the two filing vintages |
| XT-1 | Roll-forward endpoints tie to total nonaccrual loans in the nonperforming assets table |
| XT-2 | Residential real estate + auto and other = total nonaccrual loans |

Comparisons require the same scope, period basis and units; anything else is **incomparable**, never converted. A cross-vintage difference prompts review and does not by itself establish a restatement.

## Negative scenarios (local test mode)

Each scenario mutates an in-memory copy of a pinned excerpt and reruns the same extractor and engine. Scenario output is labelled TEST DATA. The read model refuses it, and exports return HTTP 409.

| Scenario | Mutation | Controls that fire |
|---|---|---|
| Roll-forward break | FY2025 Sales 760 → 790 | RF-1, RF-2, RF-3 (arithmetic) |
| Balanced comparative drift | 2025 filing's FY2024 Sales 803 → 833 and Returned to performing 963 → 933 (totals unchanged) | CV-1 only (cross-vintage) |
| Units drift | header `(in millions)` → `(in billions)` | none fail; CT-1, CV-1, XT-1 become *incomparable* |

The two failures are caught by **disjoint** controls. The drift scenario is internally consistent, so every arithmetic control still passes and only the cross-vintage control catches it.

## Views

1. **Review brief.** Headline, FY2025 waterfall with an accessible table, movement table, and three tiers of interpretation: reported fact, arithmetic decomposition, and analyst interpretation. It also lists what the disclosure leaves unexplained and the outcome of each check.
2. **Roll-forward.** Published vs recomputed values with variance and check per line, selected-year and year-over-year modes, and a category breakdown. Click any number to see its source cell.
3. **Comparative.** FY2024 in version A (FY2024 10-K) vs version B (FY2025 10-K comparative column), plus the labelled local test mode.
4. **Evidence & exports.** Fact key, accession, URL, section locator, scope sentence, row and column, cell offsets, document hash, and captured excerpt. It also shows the publisher-PDF page cross-check, every calculation that uses the value, downloads, the source register and the ingest log.

On desktop the evidence pane sits beside the table. On mobile it opens as a modal panel. The cited cell is highlighted inside a sandboxed `iframe sandbox=""` with its own `default-src 'none'` CSP.

## Exports (all stamped with the review digest)

| File | Contents |
|---|---|
| `tieout.xlsx` | Reported constants with live `SUM`/variance/`IF` formulas for every recomputation, plus comparative, driver, facts and source sheets. Recalculated independently in tests with the `formulas` engine, and a changed input makes the formulas flag a break. |
| `facts.csv` | One row per fact: key, value, status, raw text, accession, row/column labels, offsets, page, hashes |
| `manifest.json` | Sources, hashes, facts with locators, every check with inputs, derived values and the digest definition |
| `memo.pdf` | One-page analyst memo: periods, scope, drivers, check outcomes, what needs more evidence |

Samples are in [`docs/sample-exports/`](docs/sample-exports/). The reproducible snapshot is [`data/snapshot/review.json`](data/snapshot/review.json) with [`DIGEST`](data/snapshot/DIGEST).

## Documentation

- [Source register](docs/source-register.md): accessions, URLs, hashes, excerpt ranges, printed pages
- [Test evidence](docs/test-evidence.md): suites, browser test, scenarios, benchmark, visual QA
- [90-second demo script](docs/demo-script.md)
- [Hosting and sponsor integration note](docs/sponsor-integration.md)
- [Resume bullets](docs/resume-bullets.md)
- [Benchmark](docs/benchmark.json) and [screenshots](docs/screenshots/)

## Scope limitations

- One issuer, one disclosure, three fiscal years. The extractor spec is specific to this table family, by design.
- The activity table does not split flows by product, cause or forbearance status. Product composition exists only at year-ends, in the nonperforming assets table.
- "Charge-offs" here is the charge-off reduction of nonaccrual balances, not total consumer net charge-offs.
- The narrative driver (wildfire-related forbearance in residential real estate) is shown as the filing's own statement. It is not quantified, because the table does not support quantifying it.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `FILINGTRACE_DATA` | `./data` | source register, excerpts, snapshot |
| `FILINGTRACE_VAR` | `./var` | SQLite read model and exports (git-ignored) |
| `FILINGTRACE_CACHE` | `$FILINGTRACE_VAR/cache` | full originals and publisher PDFs |
| `FILINGTRACE_WEB` | `./web/out` | static UI directory |
| `SEC_USER_AGENT` | none | declared identity for `fetch` |
| `PORT` | `10000` in the container | listen port |
