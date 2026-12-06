"""Optional ingest of the full primary documents from SEC EDGAR.

Rules (see SEC "Accessing EDGAR Data" / fair access):
* only URLs pinned in the register, only on host www.sec.gov;
* a declared User-Agent with contact details is mandatory and must be supplied by the operator;
* one sequential request per second; two documents in total;
* immutable accessions: an already cached file with the pinned SHA-256 is never re-requested;
* any HTTP error, block (403/429) or hash mismatch is reported as-is. Nothing is substituted.
"""

from __future__ import annotations

import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .sources import ORIGINALS_DIR, SourceError, atomic_write_bytes, load_register, sha256_bytes, sources

MIN_INTERVAL_S = 1.0


def _check_user_agent(ua: str | None) -> str:
    ua = (ua or os.environ.get("SEC_USER_AGENT", "")).strip()
    if not ua or "@" not in ua or len(ua) < 8:
        raise SourceError(
            "user_agent_required",
            "SEC requires a declared User-Agent such as 'Jane Analyst jane@example.org'. "
            "Pass --user-agent or set SEC_USER_AGENT. No default identity is shipped.",
        )
    return ua


def fetch_originals(user_agent: str | None = None, dest: Path = ORIGINALS_DIR, opener=None) -> list[dict]:
    ua = _check_user_agent(user_agent)
    allow = set(load_register()["access_policy"]["host_allowlist"])
    open_url = opener or urllib.request.urlopen
    report = []
    last = 0.0
    for src in sources():
        target = dest / src.accession / src.primary_document
        row = {"source_id": src.source_id, "url": src.url, "path": str(target)}
        if target.exists() and sha256_bytes(target.read_bytes()) == src.original_sha256:
            row.update(status="cached", sha256=src.original_sha256)
            report.append(row)
            continue
        host = urlparse(src.url).hostname
        if host not in allow:
            row.update(status="refused", reason=f"host {host} not in allowlist")
            report.append(row)
            continue
        wait = MIN_INTERVAL_S - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(src.url, headers={"User-Agent": ua, "Accept-Encoding": "identity", "Host": host})
        try:
            with open_url(req, timeout=60) as resp:
                data = resp.read()
                status = getattr(resp, "status", 200)
        except urllib.error.HTTPError as e:
            row.update(status="http_error", http_status=e.code,
                       reason="blocked or rate limited by SEC; check the User-Agent and retry later" if e.code in (403, 429) else str(e))
            report.append(row)
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            row.update(status="unavailable", reason=str(getattr(e, "reason", e)))
            report.append(row)
            continue
        finally:
            last = time.monotonic()
        digest = sha256_bytes(data)
        if digest != src.original_sha256:
            row.update(status="hash_mismatch", http_status=status, sha256=digest, expected=src.original_sha256,
                       reason="served bytes differ from the pinned accession; not cached")
            report.append(row)
            continue
        atomic_write_bytes(target, data)
        row.update(status="downloaded", http_status=status, sha256=digest, bytes=len(data))
        report.append(row)
    return report
