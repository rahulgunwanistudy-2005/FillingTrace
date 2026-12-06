"""SQLite read model: ingest run log plus content-addressed review snapshots.

* Every ingest attempt is a row in ``runs`` with its status and error.
* A successful run upserts the snapshot keyed by digest (idempotent: same inputs, same row).
* ``current()`` serves the snapshot of the most recent *successful* run, so a failed or corrupt
  ingest never replaces the last good result.
"""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .sources import VAR_DIR

DB_PATH = VAR_DIR / "filingtrace.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  mode TEXT NOT NULL,
  status TEXT NOT NULL,
  error_code TEXT,
  error TEXT,
  digest TEXT,
  unchanged INTEGER DEFAULT 0,
  seconds REAL
);
CREATE TABLE IF NOT EXISTS snapshots (
  digest TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS facts (
  digest TEXT NOT NULL,
  key TEXT NOT NULL,
  measure TEXT NOT NULL,
  period TEXT NOT NULL,
  vintage TEXT NOT NULL,
  value INTEGER,
  status TEXT NOT NULL,
  raw_text TEXT,
  PRIMARY KEY (digest, key)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Store:
    def __init__(self, path: Path = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.execute("PRAGMA journal_mode=WAL")
        return c

    def ingest(self, mode: str, producer) -> dict:
        """Run ``producer()`` (returns a review dict) and record the outcome atomically."""
        t0 = time.perf_counter()
        started = _now()
        try:
            review = producer()
        except Exception as e:  # noqa: BLE001 - every failure is recorded, then re-raised to the caller
            code = getattr(e, "code", type(e).__name__)
            message = getattr(e, "message", str(e))
            with closing(self._conn()) as c, c:
                c.execute(
                    "INSERT INTO runs(started_at, finished_at, mode, status, error_code, error, seconds) VALUES (?,?,?,?,?,?,?)",
                    (started, _now(), mode, "failed", code, message, time.perf_counter() - t0),
                )
            return {"status": "failed", "error_code": code, "error": message, "current_digest": self.current_digest()}
        if review.get("test_mode"):
            raise ValueError("Refusing to store test-mode data in the true-source read model")
        digest = review["digest"]
        with closing(self._conn()) as c, c:  # single transaction
            payload = json.dumps(review, sort_keys=True)
            row = c.execute("SELECT payload FROM snapshots WHERE digest=?", (digest,)).fetchone()
            exists = row is not None and row[0] == payload
            if row is not None and not exists:
                # same facts and checks, different presentation metadata (e.g. capture route): keep latest payload
                c.execute("UPDATE snapshots SET payload=?, created_at=? WHERE digest=?", (payload, _now(), digest))
            if row is None:
                c.execute("INSERT INTO snapshots(digest, created_at, payload) VALUES (?,?,?)", (digest, _now(), payload))
                c.executemany(
                    "INSERT INTO facts(digest, key, measure, period, vintage, value, status, raw_text) VALUES (?,?,?,?,?,?,?,?)",
                    [(digest, f["key"], f["measure"], f["period"], f["vintage"], f["value"], f["status"], f["raw_text"]) for f in review["facts"]],
                )
            c.execute(
                "INSERT INTO runs(started_at, finished_at, mode, status, digest, unchanged, seconds) VALUES (?,?,?,?,?,?,?)",
                (started, _now(), mode, "success", digest, int(exists), time.perf_counter() - t0),
            )
        return {"status": "success", "digest": digest, "unchanged": exists, "seconds": round(time.perf_counter() - t0, 4)}

    def current_digest(self) -> str | None:
        with closing(self._conn()) as c:
            row = c.execute("SELECT digest FROM runs WHERE status='success' ORDER BY id DESC LIMIT 1").fetchone()
        return row[0] if row else None

    def current(self) -> dict | None:
        d = self.current_digest()
        if not d:
            return None
        with closing(self._conn()) as c:
            row = c.execute("SELECT payload FROM snapshots WHERE digest=?", (d,)).fetchone()
        return json.loads(row[0]) if row else None

    def runs(self, limit: int = 20) -> list[dict]:
        with closing(self._conn()) as c:
            c.row_factory = sqlite3.Row
            rows = c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
