"""Idempotent ingest, failure preservation, offline operation and the EDGAR fetch rules."""

from __future__ import annotations

import dataclasses
import io
import socket
import urllib.error

import pytest

from filingtrace import sources as srcmod
from filingtrace.fetch import fetch_originals
from filingtrace.pipeline import load_sources, run
from filingtrace.sources import SourceError, read_excerpt
from filingtrace.store import Store


@pytest.fixture()
def no_network(monkeypatch):
    def guard(*a, **k):
        raise OSError("network disabled by test")

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket.socket, "connect_ex", guard)
    monkeypatch.setattr(socket, "create_connection", guard)
    monkeypatch.setattr(socket, "getaddrinfo", guard)


def test_ingest_is_idempotent(tmp_path):
    st = Store(tmp_path / "rm.sqlite")
    a = st.ingest("excerpt", lambda: run(load_sources("excerpt")))
    b = st.ingest("excerpt", lambda: run(load_sources("excerpt")))
    assert a["status"] == b["status"] == "success"
    assert a["digest"] == b["digest"] and a["unchanged"] is False and b["unchanged"] is True
    assert len(st.runs()) == 2


def test_failed_ingest_keeps_last_good_snapshot(tmp_path):
    st = Store(tmp_path / "rm.sqlite")
    good = st.ingest("excerpt", lambda: run(load_sources("excerpt")))

    def corrupt():
        raise SourceError("excerpt_hash_mismatch", "simulated corrupt excerpt")

    bad = st.ingest("excerpt", corrupt)
    assert bad["status"] == "failed" and bad["error_code"] == "excerpt_hash_mismatch"
    assert st.current_digest() == good["digest"]
    assert st.current()["check_counts"]["pass"] == 34
    assert st.runs()[0]["status"] == "failed"


def test_test_mode_data_cannot_enter_read_model(tmp_path, loaded):
    from filingtrace.pipeline import run_scenario

    st = Store(tmp_path / "rm.sqlite")
    with pytest.raises(ValueError):
        st.ingest("excerpt", lambda: run_scenario("rollforward-break", list(loaded)))


def test_corrupt_excerpt_is_rejected():
    src = srcmod.sources()[0]
    with pytest.raises(SourceError) as e:
        read_excerpt(dataclasses.replace(src, excerpt_sha256="0" * 64))
    assert e.value.code == "excerpt_hash_mismatch"


def test_offline_build_and_api(no_network, tmp_path):
    review = run(load_sources("excerpt"))
    assert review["check_counts"]["fail"] == 0
    from fastapi.testclient import TestClient

    from filingtrace.api import app

    with TestClient(app) as c:
        assert c.get("/api/health").json()["digest"] == review["digest"]


def test_fetch_requires_declared_user_agent(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with pytest.raises(SourceError) as e:
        fetch_originals(None, dest=srcmod.ORIGINALS_DIR)
    assert e.value.code == "user_agent_required"


def test_fetch_offline_reports_unavailable_and_substitutes_nothing(no_network, tmp_path, monkeypatch):
    monkeypatch.setattr("filingtrace.fetch.MIN_INTERVAL_S", 0)
    rep = fetch_originals("Test Runner test@example.org", dest=tmp_path)
    assert {r["status"] for r in rep} == {"unavailable"}
    assert not any(tmp_path.rglob("*.htm"))


def test_fetch_blocked_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr("filingtrace.fetch.MIN_INTERVAL_S", 0)

    def opener(req, timeout):
        assert req.get_header("User-agent") == "Test Runner test@example.org"
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b""))

    rep = fetch_originals("Test Runner test@example.org", dest=tmp_path, opener=opener)
    assert all(r["status"] == "http_error" and r["http_status"] == 403 for r in rep)


def test_fetch_rejects_bytes_that_do_not_match_the_pinned_accession(tmp_path, monkeypatch):
    monkeypatch.setattr("filingtrace.fetch.MIN_INTERVAL_S", 0)

    class Resp(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    rep = fetch_originals("Test Runner test@example.org", dest=tmp_path, opener=lambda req, timeout: Resp(b"<html>not the filing</html>"))
    assert all(r["status"] == "hash_mismatch" for r in rep)
    assert not any(tmp_path.rglob("*.htm"))


def test_fetch_uses_cache_without_requests(tmp_path, monkeypatch):
    for s in srcmod.sources():
        p = tmp_path / s.accession / s.primary_document
        p.parent.mkdir(parents=True)
        if s.original_path.exists():
            p.write_bytes(s.original_path.read_bytes())
    if not all((tmp_path / s.accession / s.primary_document).exists() and (tmp_path / s.accession / s.primary_document).stat().st_size for s in srcmod.sources()):
        pytest.skip("originals not cached locally")

    def opener(req, timeout):
        raise AssertionError("cached accession must not be re-requested")

    rep = fetch_originals("Test Runner test@example.org", dest=tmp_path, opener=opener)
    assert {r["status"] for r in rep} == {"cached"}


def test_import_rejects_unknown_files(tmp_path):
    f = tmp_path / "random.htm"
    f.write_text("<html></html>")
    rep = srcmod.import_originals([f])
    assert rep[0]["status"] == "rejected"
