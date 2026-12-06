# Resume bullets

Each bullet is backed by a result reproducible from this repository: `filingtrace verify`, `pytest` (83), Playwright (12), and `docs/benchmark.json`.

- Built **FilingTrace**, an evidence-first SEC disclosure review in Python/FastAPI and Next.js. It extracts JPMorgan's consumer nonaccrual roll-forward (FY2023 to FY2025) from 13 MB 10-K HTML into 68 keyed facts (40 activity-table, 28 corroborating), each traced to its accession, printed page and byte offset. It reconciles them through 34 deterministic controls and ships a formula-driven Excel tie-out, CSV, manifest and one-page memo, all stamped with one reproducible SHA-256 digest.
- Designed the validation layer so that two injected misstatements are caught by disjoint controls: a +30 roll-forward break trips RF-1/2/3 only, and a total-preserving cross-vintage drift trips CV-1 only, while a units change is flagged as incomparable rather than converted. 83 unit tests and 12 desktop/mobile Playwright tests guard the build. A cold extraction from pinned excerpts takes 10 ms (full 25.8 MB originals: 1.95 s on an Apple M1), and the Docker image refuses to build if the digest drifts.
