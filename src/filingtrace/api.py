"""HTTP API and static host for the review app.

Public surface is read-only and serves cached evidence only: there is no endpoint that
accepts a URL or triggers a remote fetch. Test-mode scenarios run in memory on the pinned
excerpts and are never written to the read model or exported.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__
from .evidence import render_cell_view
from .exports import EXPORTS, ExportRefusedForTestData, render
from .pipeline import SCENARIOS, LoadedSource, apply_mutations, load_sources, run, run_scenario
from .sources import ROOT, sources
from .store import Store

WEB_OUT = Path(os.environ.get("FILINGTRACE_WEB", ROOT / "web" / "out"))

APP_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
           "font-src 'self' data:; connect-src 'self'; frame-src 'self'; frame-ancestors 'self'; base-uri 'self'; form-action 'none'")
EVIDENCE_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'; sandbox"

store = Store()


@asynccontextmanager
async def lifespan(_app):
    current()  # warm: build the read model offline from pinned excerpts if none exists
    yield


app = FastAPI(title="FilingTrace API", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
              lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("Content-Security-Policy", APP_CSP)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    if request.url.path.startswith("/api/") and "Cache-Control" not in resp.headers:
        resp.headers["Cache-Control"] = "no-store"
    return resp


def current() -> dict:
    review = store.current()
    if review is None:
        result = store.ingest("excerpt", lambda: run(load_sources("excerpt")))
        if result["status"] != "success":
            raise HTTPException(503, detail={"error": "no successful ingest", **result})
        review = store.current()
    return review


@lru_cache(maxsize=1)
def _loaded() -> tuple[LoadedSource, ...]:
    return tuple(load_sources("excerpt"))


@lru_cache(maxsize=8)
def _scenario(scenario_id: str) -> tuple[dict, tuple[LoadedSource, ...]]:
    base = list(_loaded())
    return run_scenario(scenario_id, base), tuple(apply_mutations(base, SCENARIOS[scenario_id]))


@app.get("/api/health")
def health():
    r = current()
    return {"status": "ok", "version": __version__, "digest": r["digest"], "versions": r["versions"],
            "check_counts": r["check_counts"], "data_label": r["data_label"]}


@app.get("/api/review")
def review():
    return current()


@app.get("/api/runs")
def runs():
    return {"current_digest": store.current_digest(), "runs": store.runs()}


def _find_fact(r: dict, key: str) -> dict:
    f = next((f for f in r["facts"] if f["key"] == key), None)
    if f is None:
        raise HTTPException(404, detail=f"Unknown fact key: {key}")
    return f


@app.get("/api/facts/{key:path}")
def fact(key: str):
    r = current()
    f = _find_fact(r, key)
    used_by = [c for c in r["checks"] if key in c["inputs"]]
    src = next(s for s in r["sources"] if s["accession"] == f["vintage"])
    return {"fact": f, "source": src, "checks": used_by}


@app.get("/api/evidence/{key:path}", response_class=HTMLResponse)
def evidence(key: str, scenario: str | None = None):
    if scenario:
        if scenario not in SCENARIOS:
            raise HTTPException(404, detail="Unknown scenario")
        r, loaded = _scenario(scenario)
        label = "TEST DATA — controlled mutation of the pinned excerpt; not a filing"
    else:
        r, loaded, label = current(), _loaded(), None
    f = _find_fact(r, key)
    ls = next(x for x in loaded if x.source.accession == f["vintage"])
    page = render_cell_view(ls, f, label)
    return HTMLResponse(page, headers={"Content-Security-Policy": EVIDENCE_CSP, "Cache-Control": "no-store"})


@app.get("/api/sources")
def list_sources():
    return {"sources": current()["sources"]}


@app.get("/api/sources/{source_id}/excerpt")
def excerpt(source_id: str):
    src = next((s for s in sources() if s.source_id == source_id), None)
    if src is None:
        raise HTTPException(404, detail="Unknown source")
    return Response(src.excerpt_path.read_bytes(), media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{src.source_id}.excerpt.html"'})


@app.get("/api/scenarios")
def scenarios():
    return {"label": "TEST MODE — controlled mutations of local copies; real filing data is never altered",
            "scenarios": [{"scenario_id": s.scenario_id, "title": s.title, "purpose": s.purpose,
                           "expected_failing_controls": list(s.expected_failing_controls)} for s in SCENARIOS.values()]}


@app.get("/api/scenarios/{scenario_id}")
def scenario(scenario_id: str):
    if scenario_id not in SCENARIOS:
        raise HTTPException(404, detail="Unknown scenario")
    return _scenario(scenario_id)[0]


@app.get("/api/exports/{name}")
def export(name: str, scenario: str | None = None):
    if name not in EXPORTS:
        raise HTTPException(404, detail="Unknown export")
    r = _scenario(scenario)[0] if scenario in SCENARIOS else current()
    try:
        data, media = render(name, r)
    except ExportRefusedForTestData as e:
        return JSONResponse({"error": "test_data_export_refused", "message": str(e)}, status_code=409)
    stem, ext = name.rsplit(".", 1)
    fname = f"filingtrace-{stem}-{r['digest'][:12]}.{ext}"
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"})


@app.exception_handler(404)
async def not_found(request: Request, exc):
    if request.url.path.startswith("/api/"):
        detail = getattr(exc, "detail", "Not found")
        return JSONResponse({"error": "not_found", "detail": detail}, status_code=404)
    page = WEB_OUT / "404.html"
    if page.exists():
        return HTMLResponse(page.read_text(encoding="utf-8"), status_code=404)
    return HTMLResponse("<h1>Not found</h1>", status_code=404)


if WEB_OUT.exists():
    app.mount("/", StaticFiles(directory=WEB_OUT, html=True), name="web")
