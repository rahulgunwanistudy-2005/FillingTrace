from __future__ import annotations

from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from conftest import ACC_2025


@pytest.fixture(scope="module")
def client():
    from filingtrace.api import app

    with TestClient(app) as c:
        yield c


def test_review_and_health_share_digest(client, review):
    assert client.get("/api/health").json()["digest"] == review["digest"]
    assert client.get("/api/review").json()["digest"] == review["digest"]


def test_fact_lookup_and_evidence_view(client):
    key = f"JPM|consumer-ex-card-nonaccrual-loans|ending_balance|FY2025|USD_millions|{ACC_2025}"
    j = client.get(f"/api/facts/{quote(key, safe='')}").json()
    assert j["fact"]["value"] == 4673 and j["source"]["accession"] == ACC_2025
    assert {c["control"] for c in j["checks"]} >= {"RF-3", "XT-1"}
    ev = client.get(f"/api/evidence/{quote(key, safe='')}")
    assert ev.status_code == 200
    assert 'class="ft-hit"' in ev.text and "4,673" in ev.text and "sandbox" in ev.headers["content-security-policy"]


def test_scenario_is_labelled_and_exports_refused(client):
    r = client.get("/api/scenarios/balanced-comparative-drift").json()
    assert r["test_mode"] is True and r["comparative"]["status"] == "fail"
    assert client.get("/api/exports/facts.csv?scenario=balanced-comparative-drift").status_code == 409


def test_export_downloads(client, review):
    resp = client.get("/api/exports/facts.csv")
    assert resp.status_code == 200 and "4673" in resp.text
    assert review["digest"][:12] in resp.headers["content-disposition"]


def test_no_endpoint_accepts_a_remote_url(client):
    spec = client.get("/api/openapi.json").json()
    params = [p["name"] for path in spec["paths"].values() for op in path.values() for p in op.get("parameters", [])]
    assert not any("url" in p.lower() for p in params)
    assert not any("fetch" in path for path in spec["paths"])


def test_unknown_fact_404(client):
    assert client.get("/api/facts/nope").status_code == 404
