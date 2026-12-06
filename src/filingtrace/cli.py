"""filingtrace command line. Every command runs the same engine as the app and exports."""

from __future__ import annotations

import argparse
import json
import platform
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

from . import __version__
from .engine import fmt, fmt_signed
from .sources import DATA_DIR, ROOT, VAR_DIR, SourceError, atomic_write_bytes

SNAPSHOT = DATA_DIR / "snapshot" / "review.json"
DIGEST_FILE = DATA_DIR / "snapshot" / "DIGEST"


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def _snapshot_bytes(review: dict) -> bytes:
    return (json.dumps(review, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def cmd_build(a) -> int:
    from .exports import write_all
    from .pipeline import load_sources, run
    from .store import Store

    mode = "original" if a.source == "originals" else "excerpt"
    st = Store()
    result = st.ingest(mode, lambda: run(load_sources(mode)))
    if result["status"] != "success":
        print(f"INGEST FAILED [{result['error_code']}]: {result['error']}", file=sys.stderr)
        print(f"Last successful digest kept: {result['current_digest']}", file=sys.stderr)
        return 2
    review = st.current()
    written = write_all(review, Path(a.out) if a.out else None)
    if a.snapshot:
        atomic_write_bytes(SNAPSHOT, _snapshot_bytes(review))
        atomic_write_bytes(DIGEST_FILE, (review["digest"] + "\n").encode())
    print(f"ingest {result['status']} ({mode}) digest {review['digest']}  unchanged={result['unchanged']}  {result['seconds']}s")
    cc = review["check_counts"]
    print(f"checks: pass {cc['pass']}  fail {cc['fail']}  incomplete {cc['incomplete']}  incomparable {cc['incomparable']}")
    for k, v in written.items():
        print(f"  wrote {k}: {v}")
    return 0 if cc["fail"] == 0 else 1


def cmd_verify(a) -> int:
    from .pipeline import load_sources, run

    review = run(load_sources("excerpt"))
    expected = DIGEST_FILE.read_text().strip() if DIGEST_FILE.exists() else None
    ok_digest = review["digest"] == expected
    ok_snapshot = SNAPSHOT.exists() and SNAPSHOT.read_bytes() == _snapshot_bytes(review)
    golden = {"FY2023": (4325, 2894, 3016, -122, 4203), "FY2024": (4203, 3225, 3502, -277, 3926), "FY2025": (3926, 4506, 3759, 747, 4673)}
    ok_golden = all(
        (s["opening"], s["additions"], s["reductions_recomputed"], s["net_change_recomputed"], s["closing_recomputed"]) == golden[s["period"]]
        for s in review["series"]
    ) and len(review["series"]) == 3
    print(f"digest       {review['digest']}")
    print(f"pinned       {expected}  -> {'MATCH' if ok_digest else 'MISMATCH'}")
    print(f"snapshot     data/snapshot/review.json -> {'IDENTICAL' if ok_snapshot else 'DIFFERS'}")
    print(f"golden table FY2023-FY2025 -> {'MATCH' if ok_golden else 'MISMATCH'}")
    print(f"checks       {review['check_counts']}")
    return 0 if (ok_digest and ok_snapshot and ok_golden and review["check_counts"]["fail"] == 0) else 1


def cmd_review(a) -> int:
    from .pipeline import load_sources, run

    r = run(load_sources("original" if a.source == "originals" else "excerpt"))
    print("JPMorgan Chase & Co. — consumer, excluding credit card, nonaccrual loan activity (USD millions)")
    print(f"{'FY':8}{'Opening':>10}{'Additions':>11}{'Reductions':>12}{'Net':>9}{'Closing':>10}  source")
    for s in r["series"]:
        print(f"{s['period']:8}{fmt(s['opening']):>10}{fmt(s['additions']):>11}{fmt(s['reductions_recomputed']):>12}{fmt_signed(s['net_change_recomputed']):>9}{fmt(s['closing_recomputed']):>10}  {s['vintage']} ({s['basis']})")
    h = r["headline"]
    print(f"\n{h['to']} vs {h['from']}: closing {fmt_signed(h['closing']['change'])}; {h['identity']['formula']} [{'holds' if h['identity']['holds'] else 'BREAK'}]")
    for c in h["components"]:
        print(f"  {c['label']:<40}{fmt_signed(c['delta']):>8}  (effect on net {fmt_signed(c['effect_on_net'])})")
    print("\nControls:")
    for c in r["checks"]:
        print(f"  [{c['status'].upper():12}] {c['id']:<44} {c['formula']}")
    comp = r["comparative"]
    print(f"\nCV-1 {comp['period']} {comp['original_vintage']} vs {comp['comparative_vintage']}: {comp['counts']}")
    print(f"digest {r['digest']}")
    return 0


def cmd_scenario(a) -> int:
    from .pipeline import SCENARIOS, run_scenario

    ids = list(SCENARIOS) if a.name == "all" else [a.name]
    out = []
    for sid in ids:
        r = run_scenario(sid)
        s = r["scenario"]
        failing = [c for c in r["checks"] if c["status"] != "pass"]
        print(f"\n== TEST DATA: {s['title']}")
        print(f"   expected failing controls: {s['expected_failing_controls'] or '(none; expect incomparable)'}")
        print(f"   observed failing controls: {s['observed_failing_controls']}   non-pass: {s['observed_non_pass']}")
        for c in failing:
            print(f"   [{c['status'].upper():12}] {c['id']:<44} {c['formula'] or c['message']}")
        out.append(s)
    if a.name == "all":
        a_ = set(next(s for s in out if s["scenario_id"] == "rollforward-break")["observed_failing_controls"])
        b_ = set(next(s for s in out if s["scenario_id"] == "balanced-comparative-drift")["observed_failing_controls"])
        print(f"\nDisjoint detection: roll-forward break {sorted(a_)} vs balanced drift {sorted(b_)} -> overlap {sorted(a_ & b_) or 'none'}")
    return 0


def cmd_fetch(a) -> int:
    from .fetch import fetch_originals

    try:
        report = fetch_originals(a.user_agent)
    except SourceError as e:
        print(f"FETCH REFUSED [{e.code}]: {e.message}", file=sys.stderr)
        return 2
    _print(report)
    return 0 if all(r["status"] in ("cached", "downloaded") for r in report) else 2


def cmd_import(a) -> int:
    from .sources import import_originals

    report = import_originals([Path(p) for p in a.paths])
    _print(report)
    return 0 if all(r["status"] == "imported" for r in report) else 2


def cmd_verify_excerpts(a) -> int:
    from .sources import verify_excerpts

    res = verify_excerpts(Path(a.dir) if a.dir else None)
    _print(res)
    return 0 if all(r["status"] == "verified" for r in res) else 2


def cmd_capture(a) -> int:
    from .sources import capture_excerpts

    _print(capture_excerpts(Path(a.dir) if a.dir else None, a.date))
    return 0


def cmd_pdf_crosscheck(a) -> int:
    """Compare the HTML-derived facts with the publisher PDF's text layer (local PDFs only)."""
    from pypdf import PdfReader

    from .pipeline import load_sources, run
    from .sources import load_register, sha256_bytes

    r = run(load_sources("excerpt"))
    reg = load_register()
    pdf_dir = Path(a.dir) if a.dir else VAR_DIR / "cache" / "publisher"
    labels = {"beginning_balance": "Beginning balance", "additions": "Additions:", "reductions.principal_payments_and_other": "Principal payments and other",
              "reductions.sales": "Sales", "reductions.charge_offs": "Charge-offs", "reductions.returned_to_performing": "Returned to performing status",
              "reductions.foreclosures_and_other_liquidations": "Foreclosures and other liquidations", "reductions.total": "Total reductions",
              "net_change": "Net changes", "ending_balance": "Ending balance"}
    results = []
    for s in reg["sources"]:
        pdf = s["publisher_pdf"]
        path = pdf_dir / Path(pdf["url"]).name
        row = {"source_id": s["source_id"], "pdf": str(path)}
        if not path.exists():
            row["status"] = "pdf_not_cached"
            results.append(row)
            continue
        data = path.read_bytes()
        row["sha256_ok"] = sha256_bytes(data) == pdf["sha256"]
        page = PdfReader(path).pages[pdf["pdf_page_index"] - 1].extract_text() or ""
        row["printed_page_ok"] = f"{pdf['printed_page']} JPMorgan Chase & Co./{s['fiscal_year']} Form 10-K" in page.replace("\n", " ")
        seg = page[page.find("Nonaccrual loan activity"):]
        mism = []
        for measure, label in labels.items():
            m = re.search(re.escape(label) + r"\s+\$?\s*([\d,()]+)\s+\$?\s*([\d,()]+)", seg)
            if not m:
                mism.append({"measure": measure, "issue": "row not found in PDF text"})
                continue
            for year, tok in zip(s["periods"], m.groups()):
                v = int(tok.replace(",", "").replace("(", "-").replace(")", ""))
                f = next(x for x in r["facts"] if x["vintage"] == s["accession"] and x["measure"] == measure and x["period"] == f"FY{year}")
                if f["value"] != v:
                    mism.append({"measure": measure, "period": f"FY{year}", "html": f["value"], "pdf": v})
        row["values_compared"] = len(labels) * 2
        row["mismatches"] = mism
        row["status"] = "agrees" if (row["sha256_ok"] and row["printed_page_ok"] and not mism) else "differs"
        results.append(row)
    _print(results)
    return 0 if all(x["status"] in ("agrees", "pdf_not_cached") for x in results) else 1


def cmd_bench(a) -> int:
    from fastapi.testclient import TestClient

    from .htmltables import parse_document
    from .pipeline import load_sources, run
    from .sources import sources as srcs

    def timeit(fn, n):
        ts = []
        for _ in range(n):
            t = time.perf_counter()
            fn()
            ts.append(time.perf_counter() - t)
        return {"runs": n, "median_ms": round(statistics.median(ts) * 1000, 2), "min_ms": round(min(ts) * 1000, 2), "max_ms": round(max(ts) * 1000, 2)}

    res = {"machine": {"platform": platform.platform(), "machine": platform.machine(), "python": platform.python_version()}}
    try:
        res["machine"]["cpu"] = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip() or platform.processor()
        res["machine"]["memory_gb"] = round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()) / 2**30, 1)
    except (OSError, ValueError):
        pass
    res["cold_extraction_excerpts"] = timeit(lambda: run(load_sources("excerpt")), a.runs)
    originals = all(s.original_path.exists() for s in srcs())
    if originals:
        res["cold_extraction_full_originals"] = timeit(lambda: run(load_sources("original")), max(3, a.runs // 4))
        sizes = [s.original_bytes for s in srcs()]
        res["full_originals_bytes"] = sum(sizes)
        txt = load_sources("original")
        res["html_parse_only_full_originals"] = timeit(lambda: [parse_document(x.text) for x in txt], 3)
    else:
        res["cold_extraction_full_originals"] = "skipped: originals not cached (run filingtrace fetch)"
    from .api import app

    with TestClient(app) as client:
        client.get("/api/review")  # warm
        res["warm_cached_review_api"] = timeit(lambda: client.get("/api/review").raise_for_status(), a.runs)
        res["warm_fact_lookup_api"] = timeit(lambda: client.get("/api/health").raise_for_status(), a.runs)
    res["measured_on"] = time.strftime("%Y-%m-%d")
    _print(res)
    if a.write:
        atomic_write_bytes(ROOT / "docs" / "benchmark.json", (json.dumps(res, indent=2) + "\n").encode())
    return 0


def cmd_export(a) -> int:
    from .exports import write_all
    from .pipeline import load_sources, run

    _print(write_all(run(load_sources("excerpt")), Path(a.out)))
    return 0


def cmd_serve(a) -> int:
    import uvicorn

    uvicorn.run("filingtrace.api:app", host=a.host, port=a.port, log_level="info")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="filingtrace", description=f"FilingTrace {__version__} — evidence-first disclosure review")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="ingest (offline by default), store read model, write exports")
    b.add_argument("--from", dest="source", choices=["excerpts", "originals"], default="excerpts")
    b.add_argument("--out", help="exports directory (default var/exports/<digest>)")
    b.add_argument("--snapshot", action="store_true", help="also rewrite data/snapshot/review.json and DIGEST")
    b.set_defaults(fn=cmd_build)

    sub.add_parser("verify", help="rebuild from pinned excerpts; compare digest, snapshot and golden figures").set_defaults(fn=cmd_verify)

    r = sub.add_parser("review", help="print the roll-forward, drivers and controls")
    r.add_argument("--from", dest="source", choices=["excerpts", "originals"], default="excerpts")
    r.set_defaults(fn=cmd_review)

    s = sub.add_parser("scenario", help="run a TEST DATA negative scenario")
    s.add_argument("name", nargs="?", default="all")
    s.set_defaults(fn=cmd_scenario)

    f = sub.add_parser("fetch", help="download the two pinned primary documents from SEC EDGAR")
    f.add_argument("--user-agent", help="'Name email@domain' (or set SEC_USER_AGENT)")
    f.set_defaults(fn=cmd_fetch)

    i = sub.add_parser("import", help="local source import of already-downloaded primary documents (hash-checked)")
    i.add_argument("paths", nargs="+")
    i.set_defaults(fn=cmd_import)

    v = sub.add_parser("verify-excerpts", help="prove each shipped excerpt equals original[start:end]")
    v.add_argument("--dir")
    v.set_defaults(fn=cmd_verify_excerpts)

    c = sub.add_parser("capture-excerpts", help="maintainer: regenerate excerpts from cached originals")
    c.add_argument("--dir")
    c.add_argument("--date")
    c.set_defaults(fn=cmd_capture)

    pc = sub.add_parser("pdf-crosscheck", help="compare facts with the publisher PDF text layer (local PDFs)")
    pc.add_argument("--dir")
    pc.set_defaults(fn=cmd_pdf_crosscheck)

    be = sub.add_parser("bench", help="time cold extraction and warm cached review")
    be.add_argument("--runs", type=int, default=20)
    be.add_argument("--write", action="store_true")
    be.set_defaults(fn=cmd_bench)

    e = sub.add_parser("export", help="write exports to a directory")
    e.add_argument("--out", required=True)
    e.set_defaults(fn=cmd_export)

    sv = sub.add_parser("serve", help="run the API and app")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.set_defaults(fn=cmd_serve)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
