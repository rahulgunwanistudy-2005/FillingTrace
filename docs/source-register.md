# Source register

Machine-readable copy: [`data/sources/register.json`](../data/sources/register.json). Every read of an excerpt or original re-verifies its SHA-256 against this register.

| | FY2025 Form 10-K | FY2024 Form 10-K |
|---|---|---|
| Role | FY2025 current year; FY2024 comparative (version B) | FY2024 current year (version A); FY2023 comparative |
| Accession | `0001628280-26-008131` | `0000019617-25-000270` |
| Filed | 2026-02-13 | 2025-02-14 |
| Primary document | [`jpm-20251231.htm`](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm) | [`jpm-20241231.htm`](https://www.sec.gov/Archives/edgar/data/19617/000001961725000270/jpm-20241231.htm) |
| Filing index | [index](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/0001628280-26-008131-index.htm) | [index](https://www.sec.gov/Archives/edgar/data/19617/000001961725000270/0000019617-25-000270-index.htm) |
| Original SHA-256 | `d832ede861119bc990b8d6c75d80124d11c542853a75e8eb0455ec54d859a94d` | `7f0f836b7491cc179fa3ed387a9d1e1cf066567a619d8b53cb3055f68011ca89` |
| Original bytes | 12,927,439 | 12,849,294 |
| Shipped excerpt | bytes 4,072,604–4,112,647 (40,043 B) | bytes 4,059,852–4,100,010 (40,158 B) |
| Excerpt SHA-256 | `b72d8b945ae6342213d6eca9d7bc072b963915e107966656957d9f1345e771b3` | `1a8b1e45f5fb4701fdd432f46e72d5092665ae59d9e89fe53d8a619a533094fc` |
| Printed page | 116 ("116 JPMorgan Chase & Co./2025 Form 10-K") | 124 |
| Publisher PDF page | 118 of `corp-10k-2025.pdf` | 126 of `corp-10k-2024.pdf` |
| PDF cross-check | all 20 activity-table values and the printed page agree | all 20 activity-table values and the printed page agree |

Issuer: JPMorgan Chase & Co., CIK 0000019617, ticker JPM.
Section: Management's discussion and analysis, Consumer Credit Portfolio, "Nonaccrual loans".
Table: "Nonaccrual loan activity", consumer excluding credit card, USD millions. The corroborating table is "Nonperforming assets" on the same page.

## Capture and integrity

- **Excerpts are byte-exact slices** of the SEC primary documents, produced by `filingtrace capture-excerpts`. They run from the section narrative through both tables and the page footer. Locators hold absolute offsets in the original document, so the excerpt route and the full-original route produce the **same digest** (`tests/test_golden.py::test_full_originals_yield_identical_digest`).
- **Facts come only from the SEC HTML.** The publisher PDFs are used solely to confirm printed pages and cross-check values (`filingtrace pdf-crosscheck`).
- **Redistribution.** The repository ships only the excerpts. Full documents and PDFs stay in the git-ignored `var/cache`.

## Access policy

- Host allowlist: `www.sec.gov`.
- A declared User-Agent is required: `--user-agent` or `SEC_USER_AGENT`, in the form "Name contact@domain".
- One request per second, sequential.
- Immutable-accession cache with a hash check.
- 403, 429, 5xx and timeouts are reported with their status, nothing is substituted, and the last good snapshot is kept.
