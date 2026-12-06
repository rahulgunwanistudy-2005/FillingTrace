"""Pinned source register, byte-exact excerpts, and originals cache.

Provenance model
----------------
* The register (``data/sources/register.json``) pins each filing by SEC accession number,
  primary document URL and the SHA-256 of the full primary document as served by EDGAR.
* The repository ships only *excerpts*: a contiguous byte range of each primary document that
  covers the cited narrative, both tables and the printed-page footer. Each excerpt records its
  ``[start, end)`` offsets in the original, its own SHA-256 and the original's SHA-256.
* When an original is available locally (``filingtrace fetch`` or ``filingtrace import``),
  ``verify_excerpts`` proves ``original[start:end] == excerpt`` byte for byte, and the full
  document can be re-extracted directly (``--from originals``). Because every locator is an
  offset into the original document, both routes yield identical facts and the same digest.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("FILINGTRACE_DATA", ROOT / "data"))
REGISTER_PATH = DATA_DIR / "sources" / "register.json"
VAR_DIR = Path(os.environ.get("FILINGTRACE_VAR", ROOT / "var"))
CACHE_DIR = Path(os.environ.get("FILINGTRACE_CACHE", VAR_DIR / "cache"))
ORIGINALS_DIR = CACHE_DIR / "originals"


class SourceError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Source:
    source_id: str
    issuer: str
    cik: str
    form: str
    fiscal_year: int
    periods: tuple[int, ...]
    accession: str
    filing_date: str
    primary_document: str
    url: str
    index_url: str
    original_sha256: str
    original_bytes: int
    excerpt_file: str
    excerpt_start: int
    excerpt_end: int
    excerpt_sha256: str
    excerpt_capture: str
    publisher_pdf: dict
    raw: dict

    @property
    def excerpt_path(self) -> Path:
        return DATA_DIR / "sources" / self.excerpt_file

    @property
    def original_path(self) -> Path:
        return ORIGINALS_DIR / self.accession / self.primary_document


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_register(path: Path = REGISTER_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sources(register: dict | None = None) -> list[Source]:
    reg = register or load_register()
    out = []
    for s in reg["sources"]:
        ex = s["excerpt"]
        out.append(Source(
            s["source_id"], reg["issuer"]["name"], reg["issuer"]["cik"], s["form"], s["fiscal_year"], tuple(s["periods"]),
            s["accession"], s["filing_date"], s["primary_document"], s["url"], s["index_url"],
            s["original"]["sha256"], s["original"]["bytes"],
            ex["file"], ex["start"], ex["end"], ex["sha256"], ex["capture_method"], s.get("publisher_pdf", {}), s,
        ))
    return out


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_excerpt(src: Source) -> tuple[str, int]:
    """Return (excerpt text, base offset). Raises if the pinned hash does not match."""
    if not src.excerpt_path.exists():
        raise SourceError("excerpt_missing", f"Pinned excerpt not found: {src.excerpt_path}")
    data = src.excerpt_path.read_bytes()
    digest = sha256_bytes(data)
    if digest != src.excerpt_sha256:
        raise SourceError("excerpt_hash_mismatch", f"{src.source_id}: excerpt SHA-256 {digest[:12]}… does not match pinned {src.excerpt_sha256[:12]}…")
    if len(data) != src.excerpt_end - src.excerpt_start:
        raise SourceError("excerpt_length_mismatch", f"{src.source_id}: excerpt length {len(data)} != pinned range {src.excerpt_end - src.excerpt_start}")
    return data.decode("utf-8"), src.excerpt_start


def read_original(src: Source, directory: Path | None = None) -> str:
    path = (directory / src.accession / src.primary_document) if directory else src.original_path
    if not path.exists():
        raise SourceError("original_missing", f"Original not cached: {path}. Run `filingtrace fetch` or `filingtrace import`.")
    data = path.read_bytes()
    digest = sha256_bytes(data)
    if digest != src.original_sha256:
        raise SourceError("original_hash_mismatch", f"{src.source_id}: original SHA-256 {digest[:12]}… does not match pinned {src.original_sha256[:12]}… (immutable accession; refusing to use it)")
    return data.decode("utf-8")


def verify_excerpts(directory: Path | None = None) -> list[dict]:
    results = []
    for src in sources():
        row = {"source_id": src.source_id, "accession": src.accession, "excerpt_sha256": src.excerpt_sha256}
        try:
            original = read_original(src, directory).encode("utf-8")
            excerpt = src.excerpt_path.read_bytes()
            row["original_sha256_ok"] = True
            row["byte_exact"] = original[src.excerpt_start : src.excerpt_end] == excerpt
            row["status"] = "verified" if row["byte_exact"] else "mismatch"
        except SourceError as e:
            row["status"] = e.code
            row["message"] = e.message
        results.append(row)
    return results


def import_originals(paths: list[Path]) -> list[dict]:
    """Local source import: copy already-downloaded primary documents into the cache.

    A file is accepted only if its SHA-256 equals the pinned hash of one registered source.
    """
    by_hash = {s.original_sha256: s for s in sources()}
    report = []
    for p in paths:
        data = Path(p).read_bytes()
        digest = sha256_bytes(data)
        src = by_hash.get(digest)
        if src is None:
            report.append({"file": str(p), "status": "rejected", "reason": "SHA-256 matches no pinned source", "sha256": digest})
            continue
        if not (src.original_path.exists() and sha256_bytes(src.original_path.read_bytes()) == digest):
            atomic_write_bytes(src.original_path, data)
        report.append({"file": str(p), "status": "imported", "source_id": src.source_id, "sha256": digest})
    return report


# --------------------------------------------------------------------------------------------
# Excerpt capture (maintainer command; reproducible from the pinned originals)
# --------------------------------------------------------------------------------------------

def compute_excerpt_range(text: str) -> tuple[int, int]:
    """Deterministic excerpt boundaries in an original primary document.

    Start: the ``<div`` that opens the residential real estate narrative paragraph cited as the
    filing's own explanation. End: the close of the printed-page footer table that follows the
    consumer nonaccrual activity table.
    """
    m = re.search(r"Retained nonaccrual loans (?:increased|decreased)", text)
    if not m:
        raise SourceError("capture_failed", "Narrative anchor not found")
    start = text.rfind("<div", 0, m.start())
    scope = text.find("changes in consumer, excluding credit card, nonaccrual loans", m.end())
    if scope < 0:
        raise SourceError("capture_failed", "Scope sentence not found")
    table_end = text.find("</table>", scope) + len("</table>")
    footer = re.search(r"JPMorgan Chase &amp; Co\./\d{4} Form 10-K", text[table_end:])
    if not footer:
        raise SourceError("capture_failed", "Page footer not found after table")
    end = text.find("</table>", table_end + footer.end()) + len("</table>")
    return start, end


def capture_excerpts(directory: Path | None = None, captured_on: str | None = None) -> list[dict]:
    reg = load_register()
    out = []
    for s in reg["sources"]:
        src = next(x for x in sources(reg) if x.source_id == s["source_id"])
        text = read_original(src, directory)
        raw = text.encode("utf-8")
        start, end = compute_excerpt_range(text)
        excerpt = raw[start:end]
        path = DATA_DIR / "sources" / s["excerpt"]["file"]
        atomic_write_bytes(path, excerpt)
        s["excerpt"].update({"start": start, "end": end, "sha256": sha256_bytes(excerpt), "bytes": len(excerpt)})
        if captured_on:
            s["excerpt"]["captured_on"] = captured_on
        out.append({"source_id": src.source_id, "start": start, "end": end, "bytes": len(excerpt), "sha256": sha256_bytes(excerpt)})
    atomic_write_bytes(REGISTER_PATH, (json.dumps(reg, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return out
