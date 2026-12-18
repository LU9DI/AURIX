"""Aggregate-only end-to-end audit of a local consented corpus dir.

Recomputes, from the local files themselves (never trusting the
stored aggregate): manifest validation, per-document SHA-256 /
token-count / shingle-hash integrity, pinned-shard provenance,
per-license allowlist, secret/e-mail rescan counts, and a shadow
pipeline run through the real ``KnowledgeIndex`` (temporary DB).
The report carries counts and hashes only -- no document text, no
ids, no local paths. A shadow pass is pipeline evidence only:
without judged queries/qrels and maintainer real use it is never
promotion evidence (docs/REAL_CORPUS_PROMOTION_SPEC.md section 1).

CLI: ``python -m aurix.evaluation.corpus_audit CORPUS_DIR``
exit 0 = audit pass, 2 = audit failed/blocked.
Expected layout: manifest.json, aggregate.json, docs/**/*.txt and
the pinned shard files named in the aggregate.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import tempfile
import time
from typing import Any

from aurix.evaluation.common_corpus_intake import (
    license_allowed,
    scan_excluded,
)
from aurix.evaluation.consented_corpus import (
    shingle_hashes,
    validate_consented_manifest,
)
from aurix.knowledge import KnowledgeIndex

_TOKEN_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
SHADOW_QUERIES = (
    "lei artigo governo", "tribunal processo decisão",
    "saúde pública vacinação", "educação escola alunos",
    "economia mercado trabalho", "public health policy",
    "climate change report", "history war century",
    "science research data", "law court rights",
    "python function return", "javascript const function",
    "java class public", "database query index",
    "machine learning model", "software open source license",
    "geschichte stadt", "histoire france", "historia ciudad",
    "storia città",
)


def _sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def audit_corpus(corpus_dir: str | pathlib.Path, *,
                 shadow: bool = True) -> dict[str, Any]:
    """Audit a local corpus dir; aggregate report, never raises."""
    root = pathlib.Path(corpus_dir)
    checks: dict[str, bool] = {}
    report: dict[str, Any] = {"schema": "corpus-audit/v1",
                              "verdict": "blocked", "checks": checks,
                              "promotion_eligible": False}
    try:
        manifest = json.loads(
            (root / "manifest.json").read_text(encoding="utf-8"))
        aggregate = json.loads(
            (root / "aggregate.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        report["blockers"] = ["unreadable-manifest-or-aggregate"]
        return report
    validation = validate_consented_manifest(manifest)
    report["validator"] = validation
    checks["validator_pass"] = validation["verdict"] == "pass"
    checks["promotion_blocked"] = \
        validation["promotion_eligible"] is False
    docs = manifest.get("documents") or []
    by_hash = {d.get("content_sha256"): d for d in docs
               if isinstance(d, dict)}
    files = sorted((root / "docs").rglob("*.txt")) \
        if (root / "docs").is_dir() else []
    hash_match = token_match = shingle_match = 0
    secret_docs = email_docs = unreadable = 0
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            unreadable += 1
            continue
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        doc = by_hash.get(digest)
        if doc is None:
            continue
        hash_match += 1
        if len(_TOKEN_RE.findall(text.lower())) == doc["token_count"]:
            token_match += 1
        if shingle_hashes(text) == doc["shingle_hashes"]:
            shingle_match += 1
        excluded = scan_excluded(text)
        secret_docs += excluded == "secret-pattern"
        email_docs += excluded == "email-pattern"
    report["integrity"] = {
        "documents_declared": len(docs), "files_found": len(files),
        "hash_match": hash_match, "token_count_match": token_match,
        "shingle_match": shingle_match, "unreadable": unreadable,
        "secret_pattern_docs": secret_docs,
        "email_pattern_docs": email_docs,
    }
    checks["integrity_complete"] = (
        len(docs) == len(files) == hash_match == token_match
        == shingle_match and unreadable == 0)
    checks["rescan_clean"] = secret_docs == 0 and email_docs == 0
    metrics = validation.get("metrics") or {}
    checks["dedup_clean"] = metrics.get("exact_duplicates") == 0 \
        and metrics.get("near_duplicate_documents") == 0
    checks["quality_floor"] = metrics.get("median_tokens", 0) >= 50 \
        and metrics.get("p10_tokens", 0) >= 20 \
        and metrics.get("short_doc_share") == 0.0
    sources = manifest.get("sources") or []
    checks["provenance_declared"] = bool(sources) and all(
        s.get("consent_basis") == "public-license"
        and str(s.get("origin", "")).startswith("https://")
        and str(s.get("license_or_consent_ref", "")).strip()
        for s in sources if isinstance(s, dict)) \
        and len(sources) == metrics.get("sources_declared")
    by_license = aggregate.get("by_license") or {}
    report["licenses"] = {
        "labels": len(by_license),
        "documents": sum(v for v in by_license.values()
                         if type(v) is int),
        "all_allowlisted": bool(by_license) and all(
            license_allowed(label) for label in by_license),
    }
    checks["licenses_allowlisted"] = \
        report["licenses"]["all_allowlisted"] \
        and report["licenses"]["documents"] == len(docs)
    shard_results = []
    for shard in aggregate.get("shards") or []:
        name = pathlib.Path(str(shard.get("path", ""))).name
        local = root / name
        ok = local.is_file() \
            and local.stat().st_size == shard.get("size") \
            and _sha256_file(local) == shard.get("sha256")
        shard_results.append({"file": name, "pinned_match": ok})
    report["shards"] = shard_results
    checks["shards_pinned"] = bool(shard_results) and all(
        s["pinned_match"] for s in shard_results)
    if shadow:
        report["shadow"] = _shadow_pipeline(root / "docs")
        checks["shadow_pipeline"] = \
            report["shadow"]["files_indexed"] == len(docs) \
            and report["shadow"]["chunks"] >= len(docs) \
            and report["shadow"]["queries_nonempty"] >= 18
    report["verdict"] = "pass" if checks and all(checks.values()) \
        else "blocked"
    return report


def _shadow_pipeline(docs_root: pathlib.Path) -> dict[str, Any]:
    """Index + fixed queries through KnowledgeIndex; counts only."""
    with tempfile.TemporaryDirectory() as tmp:
        index = KnowledgeIndex(pathlib.Path(tmp) / "shadow.db")
        indexed = index.index_path(docs_root)
        stats = index.stats()
        latencies, nonempty = [], 0
        for query in SHADOW_QUERIES:
            start = time.perf_counter()
            hits = index.search(query, limit=5)
            latencies.append((time.perf_counter() - start) * 1000)
            nonempty += bool(hits)
    latencies.sort()
    return {"files_indexed": stats["files"], "chunks": stats["chunks"],
            "skipped_files": indexed.get("skipped_files"),
            "queries": len(SHADOW_QUERIES),
            "queries_nonempty": nonempty,
            "p95_ms": round(latencies[int(0.95 * len(latencies)) - 1], 1),
            "median_ms": round(latencies[len(latencies) // 2], 1)}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(json.dumps({"schema": "corpus-audit/v1",
                          "verdict": "blocked",
                          "blockers": ["usage"]}))
        return 2
    report = audit_corpus(args[0])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["verdict"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
