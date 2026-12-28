"""Local, dependency-free retrieval for AURIX knowledge bases.

This is lexical retrieval (not a vector database): it works offline, requires no
embeddings or model tokens, preserves source paths, and never executes indexed content.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any

from aurix.ingest import EXTRACTOR_VERSION, SUPPORTED_SUFFIXES, IngestError, extract_document
from aurix.retrieval_fusion import CONFIG as RETRIEVAL_CONFIG
from aurix.tools.workspace import _is_ignored, _is_sensitive

__all__ = ["KnowledgeIndex", "SUPPORTED_SUFFIXES", "audit_citations", "make_citation_id"]

CITATION_RE = re.compile(r"aurix:cite:[0-9a-f]{12}:\d+:[0-9a-f]{12}")


def make_citation_id(source_sha256: str, chunk_no: int, chunk_sha256: str) -> str:
    """Content-addressed citation: verifiable from hashes alone, no path leak."""
    return f"aurix:cite:{source_sha256[:12]}:{chunk_no}:{chunk_sha256[:12]}"


def audit_citations(message: str, evidence: list[dict[str, Any]]) -> dict[str, Any]:
    """Check citations in an answer against the evidence actually retrieved.

    A valid citation only proves the answer points at a retrieved chunk
    (status stays "pendente"); it never proves the claim is true. Invented
    citation ids are reported as invalid, never silently accepted.
    """
    retrieved: list[str] = []
    for entry in evidence:
        cid = entry.get("citation_id")
        if not cid and isinstance(entry.get("evidence"), dict):
            cid = entry["evidence"].get("citation_id")
        if isinstance(cid, str) and cid not in retrieved:
            retrieved.append(cid)
    cited = list(dict.fromkeys(CITATION_RE.findall(message or "")))
    valid = [c for c in cited if c in retrieved]
    invalid = [c for c in cited if c not in retrieved]
    if invalid:
        status = "cited_with_invalid"
    elif valid:
        status = "cited_valid"
    elif retrieved:
        status = "retrieved_but_uncited"
    else:
        status = "no_retrieved_evidence"
    return {
        "schema": "aurix.citation-audit/v1",
        "status": status,
        "evidence_status": "pendente",
        "cited": cited,
        "valid": valid,
        "invalid": invalid,
        "retrieved": retrieved,
    }
EXCLUDED_PARTS = {
    ".git",
    ".aurix",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
}
WORD_RE = re.compile(r"[\w.-]{2,}", re.UNICODE)


def _terms(text: str) -> list[str]:
    return [w.casefold() for w in WORD_RE.findall(text)]


def _chunks(text: str, size: int = 1800, overlap: int = 180) -> list[str]:
    if not 300 <= size <= 8000 or not 0 <= overlap < size:
        raise ValueError("chunk size must be 300..8000 and overlap must be smaller than size")
    text = text.replace("\r\n", "\n")
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            boundary = text.rfind("\n", start + size // 2, end)
            if boundary > start:
                end = boundary
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


class KnowledgeIndex:
    """Persistent SQLite index with a small BM25-like ranker."""

    def __init__(self, path: str | Path = ".aurix/knowledge.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, fingerprint TEXT NOT NULL,
                chunk_no INTEGER NOT NULL, content TEXT NOT NULL, terms TEXT NOT NULL,
                UNIQUE(source, fingerprint, chunk_no))""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_source ON chunks(source)")
            conn.execute("""CREATE TABLE IF NOT EXISTS indexed_sources (
                root TEXT NOT NULL, source TEXT NOT NULL, fingerprint TEXT NOT NULL,
                PRIMARY KEY(root, source))""")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_indexed_sources_root ON indexed_sources(root)"
            )
            # Additive migration for pre-multi-format indexes: legacy rows
            # keep NULL format/locator and are re-extracted on next sync
            # (extractor_version mismatch), never silently trusted.
            chunk_cols = {r[1] for r in conn.execute("PRAGMA table_info(chunks)")}
            for col in ("format", "locator"):
                if col not in chunk_cols:
                    conn.execute(f"ALTER TABLE chunks ADD COLUMN {col} TEXT")
            source_cols = {r[1] for r in conn.execute("PRAGMA table_info(indexed_sources)")}
            if "extractor_version" not in source_cols:
                conn.execute("ALTER TABLE indexed_sources ADD COLUMN extractor_version TEXT")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def index_path(
        self,
        path: str | Path,
        *,
        max_file_bytes: int = 5_000_000,
        max_files: int = 20_000,
        chunk_chars: int = 1800,
    ) -> dict[str, Any]:
        """Incrementally index a file or directory and remove stale entries for that root.

        Unchanged files are not re-read into SQLite. Deletions are applied only after a
        complete scan; if the file limit truncates a scan, stale-source cleanup is skipped.
        Symlinks and excluded directories are never traversed or indexed.
        Multi-format extraction (aurix.ingest) keeps a locator per chunk;
        files that fail extraction are skipped with a named reason and any
        previously indexed chunks for them are pruned as stale.
        """

        requested_root = Path(path).expanduser()
        if requested_root.is_symlink():
            raise ValueError("index path must exist and must not be a symlink")
        root = requested_root.resolve()
        if not root.exists():
            raise ValueError("index path must exist and must not be a symlink")
        root_key = str(root)
        candidates = [root] if root.is_file() else sorted(root.rglob("*"))
        indexed_files = unchanged_files = skipped_files = indexed_chunks = removed_files = 0
        formats: dict[str, int] = {}
        skipped_reasons: dict[str, int] = {}
        warnings: dict[str, int] = {}
        seen_sources: set[str] = set()
        scanned_supported = 0
        scan_complete = True

        for candidate in candidates:
            try:
                if (
                    candidate.is_symlink()
                    or not candidate.is_file()
                    or candidate.suffix.lower() not in SUPPORTED_SUFFIXES
                ):
                    continue
                rel_parts = candidate.relative_to(root if root.is_dir() else root.parent).parts
                if any(part in EXCLUDED_PARTS for part in rel_parts):
                    continue
                # Reuse the workspace sensitive/ignored policy (case-insensitive).
                # Include the root's own name (and, for a single file, its parent
                # directory name) so indexing a sensitive file or directory
                # directly is refused too, without letting ancestors above the
                # requested root contaminate the decision. Sensitive files are
                # deliberately kept out of seen_sources so stale cleanup below
                # removes chunks indexed before this policy existed.
                policy_path = candidate.relative_to(
                    root.parent if root.is_dir() else root.parent.parent
                )
                if _is_ignored(policy_path) or _is_sensitive(policy_path):
                    skipped_files += 1
                    skipped_reasons["sensitive_or_ignored"] = (
                        skipped_reasons.get("sensitive_or_ignored", 0) + 1
                    )
                    continue
                source = str(candidate.resolve())
                scanned_supported += 1
                if scanned_supported > max_files:
                    scan_complete = False
                    break
                if candidate.stat().st_size > max_file_bytes:
                    skipped_files += 1
                    skipped_reasons["too_large"] = skipped_reasons.get("too_large", 0) + 1
                    continue
                raw_bytes = candidate.read_bytes()
                if not raw_bytes.strip():
                    skipped_files += 1
                    skipped_reasons["empty"] = skipped_reasons.get("empty", 0) + 1
                    continue
                # Fingerprint is the raw file hash: auditable against the
                # file on disk regardless of format/encoding/extraction.
                fingerprint = hashlib.sha256(raw_bytes).hexdigest()
                with self._connect() as conn:
                    previous = conn.execute(
                        "SELECT fingerprint, extractor_version FROM indexed_sources "
                        "WHERE root = ? AND source = ?",
                        (root_key, source),
                    ).fetchone()
                    if (
                        previous is not None
                        and previous["fingerprint"] == fingerprint
                        and previous["extractor_version"] == EXTRACTOR_VERSION
                    ):
                        unchanged_files += 1
                        seen_sources.add(source)
                        fmt = candidate.suffix.lower().lstrip(".")
                        formats[fmt] = formats.get(fmt, 0) + 1
                        continue
                    document = extract_document(candidate, raw_bytes)
                    # Chunk inside each segment so a chunk never mixes
                    # locators (pages/sheets/sections stay auditable).
                    pieces: list[tuple[str, dict[str, Any]]] = []
                    for segment in document.segments:
                        sub = _chunks(segment.text, size=chunk_chars)
                        for part, piece in enumerate(sub, 1):
                            locator = dict(segment.locator)
                            if len(sub) > 1:
                                locator["chunk_part"] = part
                                locator["chunk_parts"] = len(sub)
                            pieces.append((piece, locator))
                    if not pieces:
                        raise IngestError("no_extractable_text")
                    conn.execute("DELETE FROM chunks WHERE source = ?", (source,))
                    for i, (chunk, locator) in enumerate(pieces):
                        conn.execute(
                            "INSERT INTO chunks(source, fingerprint, chunk_no, content, "
                            "terms, format, locator) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (
                                source,
                                fingerprint,
                                i,
                                chunk,
                                " ".join(_terms(chunk)),
                                document.format,
                                json.dumps(locator, ensure_ascii=False, sort_keys=True),
                            ),
                        )
                    conn.execute(
                        "INSERT INTO indexed_sources(root, source, fingerprint, "
                        "extractor_version) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(root, source) DO UPDATE SET "
                        "fingerprint = excluded.fingerprint, "
                        "extractor_version = excluded.extractor_version",
                        (root_key, source, fingerprint, EXTRACTOR_VERSION),
                    )
                seen_sources.add(source)
                indexed_files += 1
                indexed_chunks += len(pieces)
                formats[document.format] = formats.get(document.format, 0) + 1
                for warning in document.warnings:
                    warnings[warning] = warnings.get(warning, 0) + 1
            except IngestError as exc:
                skipped_files += 1
                skipped_reasons[exc.reason] = skipped_reasons.get(exc.reason, 0) + 1
            except (OSError, UnicodeError, ValueError):
                skipped_files += 1
                skipped_reasons["read_error"] = skipped_reasons.get("read_error", 0) + 1

        # Never prune after a truncated scan. Scope cleanup to the exact root so indexing
        # overlapping roots cannot accidentally delete each other's source registrations.
        # seen_sources is authoritative for files and directories alike: a
        # refused (sensitive/ignored) single file yields an empty set, so its
        # previously indexed chunks are pruned as stale.
        active_sources = seen_sources
        if scan_complete:
            with self._connect() as conn:
                tracked = conn.execute(
                    "SELECT source FROM indexed_sources WHERE root = ?", (root_key,)
                ).fetchall()
                stale = [row["source"] for row in tracked if row["source"] not in active_sources]
                for source in stale:
                    conn.execute(
                        "DELETE FROM indexed_sources WHERE root = ? AND source = ?",
                        (root_key, source),
                    )
                    other_owner = conn.execute(
                        "SELECT 1 FROM indexed_sources WHERE source = ? LIMIT 1", (source,)
                    ).fetchone()
                    if other_owner is None:
                        conn.execute("DELETE FROM chunks WHERE source = ?", (source,))
                # Migrate legacy entries created before root ownership metadata existed.
                # Restrict the cleanup to paths physically inside this root.
                if root.is_dir():
                    all_sources = conn.execute("SELECT DISTINCT source FROM chunks").fetchall()
                    for row in all_sources:
                        source = row["source"]
                        try:
                            inside_root = Path(source).is_relative_to(root)
                        except (OSError, ValueError):
                            inside_root = False
                        if inside_root and source not in active_sources:
                            owner = conn.execute(
                                "SELECT 1 FROM indexed_sources WHERE source = ? LIMIT 1", (source,)
                            ).fetchone()
                            if owner is None:
                                conn.execute("DELETE FROM chunks WHERE source = ?", (source,))
                                removed_files += 1
                else:
                    # A single-file sync has an exact source identity.
                    if str(root) not in active_sources:
                        owner = conn.execute(
                            "SELECT 1 FROM indexed_sources WHERE source = ? LIMIT 1", (str(root),)
                        ).fetchone()
                        if owner is None:
                            conn.execute("DELETE FROM chunks WHERE source = ?", (str(root),))
                removed_files = max(removed_files, len(stale))

        return {
            "indexed_files": indexed_files,
            "unchanged_files": unchanged_files,
            "indexed_chunks": indexed_chunks,
            "removed_files": removed_files,
            "skipped_files": skipped_files,
            "skipped_reasons": dict(sorted(skipped_reasons.items())),
            "warnings": dict(sorted(warnings.items())),
            "formats": dict(sorted(formats.items())),
            "extractor_version": EXTRACTOR_VERSION,
            "scan_complete": scan_complete,
            "database": str(self.path),
        }

    def search(self, query: str, *, limit: int = 5, max_chars: int = 1800) -> list[dict[str, Any]]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty text")
        limit = max(1, min(int(limit), 20))
        terms = list(dict.fromkeys(_terms(query)))
        if not terms:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, source, fingerprint, chunk_no, content, terms, format, locator "
                "FROM chunks"
            ).fetchall()
        if not rows:
            return []
        n = len(rows)
        term_sets = [set(row["terms"].split()) for row in rows]
        df = {term: sum(1 for ts in term_sets if term in ts)
              for term in terms}
        scored = []
        for row in rows:
            doc_terms = row["terms"].split()
            if not doc_terms:
                continue
            counts: dict[str, int] = {}
            for term in doc_terms:
                counts[term] = counts.get(term, 0) + 1
            score = 0.0
            for term in terms:
                freq = counts.get(term, 0)
                if freq:
                    idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
                    score += (
                        idf * (freq * 2.2) / (freq + 1.2 * (0.25 + 0.75 * len(doc_terms) / 300))
                    )
            if score > 0:
                scored.append((score, row))
        scored.sort(key=lambda pair: (-pair[0], pair[1]["source"], pair[1]["chunk_no"]))
        return [
            self._hit(row, rank=rank, score=round(score, 4), max_chars=max_chars)
            for rank, (score, row) in enumerate(scored[:limit], 1)
        ]

    @staticmethod
    def _hit(row: sqlite3.Row, *, rank: int | None, score: float | None,
             max_chars: int = 1800) -> dict[str, Any]:
        chunk_sha = hashlib.sha256(row["content"].encode("utf-8")).hexdigest()
        citation_id = make_citation_id(row["fingerprint"], row["chunk_no"] + 1, chunk_sha)
        fmt = row["format"] or Path(row["source"]).suffix.lower().lstrip(".") or "unknown"
        try:
            locator = json.loads(row["locator"]) if row["locator"] else {"kind": "chunk"}
        except (json.JSONDecodeError, TypeError):
            locator = {"kind": "chunk"}
        if not isinstance(locator, dict):
            locator = {"kind": "chunk"}
        # Provenance for the real retrieval path: retrieved is "pendente",
        # never verified fact. This path is lexical BM25 only (no e5/RRF
        # applied here); absent detection stays a declared limitation.
        return {
            "source": row["source"],
            "chunk": row["chunk_no"] + 1,
            "rank": rank,
            "score": score,
            "format": fmt,
            "locator": locator,
            "citation_id": citation_id,
            "content": row["content"][:max_chars],
            "evidence": {
                "schema": "aurix.evidence/v1",
                "status": "pendente",
                "retriever": "bm25-lexical",
                "source": row["source"],
                "chunk": row["chunk_no"] + 1,
                "rank": rank,
                "score": score,
                "format": fmt,
                "locator": locator,
                "citation_id": citation_id,
                "extractor_version": EXTRACTOR_VERSION,
                "source_sha256": row["fingerprint"],
                "chunk_sha256": chunk_sha,
                "absent_limitation": RETRIEVAL_CONFIG.absent_limitation,
            },
        }

    def resolve_citation(self, citation_id: str) -> dict[str, Any] | None:
        """Resolve a citation id back to its chunk, or None if not in index.

        Also re-hashes the source file when it still exists, so an auditor
        can tell whether the cited bytes are still the indexed bytes
        (``source_file_status``: match / changed / missing / unreadable).
        """
        if not isinstance(citation_id, str) or not CITATION_RE.fullmatch(citation_id):
            return None
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, source, fingerprint, chunk_no, content, terms, format, locator "
                "FROM chunks WHERE fingerprint LIKE ? AND chunk_no = ?",
                (citation_id.split(":")[2] + "%", int(citation_id.split(":")[3]) - 1),
            ).fetchall()
        for row in rows:
            hit = self._hit(row, rank=None, score=None, max_chars=len(row["content"]))
            if hit["citation_id"] != citation_id:
                continue
            source_path = Path(row["source"])
            try:
                current = hashlib.sha256(source_path.read_bytes()).hexdigest()
                status = "match" if current == row["fingerprint"] else "changed"
            except FileNotFoundError:
                status = "missing"
            except OSError:
                status = "unreadable"
            hit["source_file_status"] = status
            return hit
        return None

    def all_chunks(self, *, limit: int = 5000) -> list[dict[str, Any]]:
        """Bounded full-corpus chunk listing for semantic (e5) ranking.

        Deterministic order; callers that pass ``limit + 1`` can detect
        truncation instead of silently claiming full coverage.
        """
        limit = max(1, min(int(limit), 100_000))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, source, fingerprint, chunk_no, content, terms,"
                " format, locator FROM chunks"
                " ORDER BY source, chunk_no LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            self._hit(row, rank=None, score=None,
                      max_chars=len(row["content"]))
            for row in rows
        ]

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS chunks, COUNT(DISTINCT source) AS files FROM chunks"
            ).fetchone()
        return {"files": int(row["files"]), "chunks": int(row["chunks"])}
