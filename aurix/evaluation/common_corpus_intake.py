"""Public consented corpus source: PleIAs/common_corpus pinned shard.

Pre-registered in docs/PUBLIC_CONSENTED_CORPUS_SOURCE.md (2026-12-18)
before any download. The dataset declares no single license; every
document carries its own, so selection filters per document through
a permissive allowlist (public domain / CC0 / CC-BY without
SA-NC-ND / MIT / Apache / BSD / ...). Copyleft, share-alike,
non-commercial, no-derivatives and unknown licenses never enter --
the recorded dual-licensing direction (restrictive public +
commercial) is the compatibility bar.

Fail-closed download: the Hub API record (public, not gated,
revision, LFS oid, size) must match the pinned constants before any
byte is fetched; the shard streams to a ``.part`` file outside the
repo under a size cap, its SHA-256 must match the pinned oid, and
the Parquet magic ``PAR1`` must frame the file. Parquet is data:
nothing from the shard is executed, imported or unpickled. Reading
needs the optional ``pyarrow`` dependency; its absence is a stable
error, never a silent fallback.

Output is local only: kept documents, the intake declaration, the
manifest (hashes/shingles, via ``consented_intake``) and an
aggregate report. The aggregate carries counts only -- no document
text, titles or identifiers. Passing the validator with this public
corpus proves the pipeline and the source; it is NOT promotion
evidence (docs/REAL_CORPUS_PROMOTION_SPEC.md section 1: public data
is not the maintainer's real use), so the aggregate always records
``promotion_eligible: false`` with that reason.

CLI: ``python -m aurix.evaluation.common_corpus_intake --out DIR``
prints the aggregate JSON; exit 0 = validator pass, 2 = refused.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import pathlib
import re
import sys
import urllib.request
from collections.abc import Iterable
from typing import Any

from aurix.evaluation.consented_corpus import (
    shingle_hashes,
    validate_consented_manifest,
)
from aurix.evaluation.consented_intake import build_manifest

DATASET = "PleIAs/common_corpus"
REVISION = "41a168bb09f9f77ab1161c1ad2dd6c82b0172d0b"
SHARDS = (
    ("common_corpus_1/subset_100_1.parquet", 429_962_586,
     "4ee719a130b7f86978b08c20cc9f490309e2bae2a5c0df4f04fd427365530f07"),
    ("common_corpus_1/subset_100_2.parquet", 432_006_255,
     "9fe4ba76b9c2fa2ef06bde654b0396f1d2c1de4d939907b43173efe89580fc49"),
)
SHARD_PATH, SHARD_SIZE, SHARD_SHA256 = SHARDS[0]
ORIGIN = "https://huggingface.co/datasets/PleIAs/common_corpus"
TARGET_DOCUMENTS = 6000
MIN_META_TOKENS = 50
MAX_META_TOKENS = 600
MIN_TEXT_TOKENS = 50
MAX_TEXT_TOKENS = 800
MAX_SOURCE_SHARE = 0.30
MAX_CATEGORY_SHARE = 0.40
MAX_ENGLISH_SHARE = 0.60
LANGUAGE_MAP = {
    "english": "en", "portuguese": "pt", "spanish": "es",
    "french": "fr", "german": "de", "italian": "it", "dutch": "nl",
    "en": "en", "pt": "pt", "es": "es", "fr": "fr", "de": "de",
    "it": "it", "nl": "nl",
    "python": "python", "javascript": "javascript",
    "typescript": "typescript", "java": "java", "c": "c",
    "c++": "c++", "c#": "c#", "php": "php", "go": "go",
    "shell": "shell", "rust": "rust",
}
NEAR_DUP_JACCARD = 0.8

_TOKEN_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
_SECRET_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}\b"
    r"|\bsk-[A-Za-z0-9]{20,}\b"
    r"|(?i:\b(api[_-]?key|password|passwd|secret|bearer)\s*[:=]\s*\S+)")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_DENY_LICENSE = re.compile(
    r"share.?alike|non.?commercial|no.?derivatives?|\bsa\b|\bnc\b"
    r"|\bnd\b|\bgpl\b|\blgpl\b|\bagpl\b|\bmpl\b|\beupl\b|\bcddl\b"
    r"|\bepl\b|\becl\b|ms-pl|bsd-4|unknown|other|proprietary"
    r"|all rights reserved")
_ALLOW_LICENSE = re.compile(
    r"public domain|cc0|cc[ -]by(?![ -](sa|nc|nd))"
    r"|creative commons attribution(?!\s*-?\s*(share|non|no))"
    r"|\bmit\b|apache|\bbsd\b|\bisc\b|\bpsf\b"
    r"|python software foundation|licence ouverte|license ouverte"
    r"|etalab|odc[ -]by|open data commons attribution|unlicense"
    r"|\bzlib\b|boost software")


class SourceError(ValueError):
    """Refusal with a stable code; never carries content or paths."""


def license_allowed(license_name: Any) -> bool:
    """Permissive per-document license allowlist, denylist first.

    Composite licenses (comma-separated) require every component to
    pass the allowlist; one permissive component never carries an
    unlisted one.
    """
    if not isinstance(license_name, str):
        return False
    name = license_name.strip().lower()
    if not name:
        return False
    for component in name.split(","):
        component = component.strip()
        if not component or _DENY_LICENSE.search(component) \
                or not _ALLOW_LICENSE.search(component):
            return False
    return True


def scan_excluded(text: str) -> str | None:
    """Return the exclusion code for secret/PII patterns, else None."""
    if _SECRET_RE.search(text):
        return "secret-pattern"
    if _EMAIL_RE.search(text):
        return "email-pattern"
    return None


def verify_shard_bytes(head: bytes, tail: bytes, size: int,
                       sha256: str, *, expected_size: int = SHARD_SIZE,
                       expected_sha256: str = SHARD_SHA256) -> None:
    """Pinned size/hash and Parquet framing, or refuse."""
    if size != expected_size:
        raise SourceError("shard-size")
    if sha256 != expected_sha256:
        raise SourceError("shard-sha256")
    if head[:4] != b"PAR1" or tail[-4:] != b"PAR1":
        raise SourceError("shard-magic")


def _hub_json(url: str) -> Any:
    request = urllib.request.Request(
        url, headers={"User-Agent": "aurix-corpus-intake/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def verify_hub_record() -> None:
    """Dataset public/not gated and shard oid pinned, before download."""
    try:
        record = _hub_json(
            f"https://huggingface.co/api/datasets/{DATASET}")
        tree = _hub_json(
            f"https://huggingface.co/api/datasets/{DATASET}"
            f"/tree/{REVISION}/common_corpus_1?recursive=false")
    except (OSError, ValueError):
        raise SourceError("hub-unreachable") from None
    if record.get("gated") or record.get("private"):
        raise SourceError("hub-gated")
    by_path = {e.get("path"): e for e in tree}
    for path, size, sha256 in SHARDS:
        entry = by_path.get(path)
        if entry is None or entry.get("size") != size \
                or (entry.get("lfs") or {}).get("oid") != sha256:
            raise SourceError("hub-shard-mismatch")


def download_shard(destination: pathlib.Path,
                   shard: tuple = SHARDS[0]) -> pathlib.Path:
    """Stream a pinned shard, verify hash/magic, then rename."""
    shard_path, shard_size, shard_sha256 = shard
    if destination.is_file():
        _verify_file(destination, shard)
        return destination
    verify_hub_record()
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_suffix(destination.suffix + ".part")
    url = (f"https://huggingface.co/datasets/{DATASET}/resolve/"
           f"{REVISION}/{shard_path}")
    request = urllib.request.Request(
        url, headers={"User-Agent": "aurix-corpus-intake/0.1"})
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=120) as response, \
                part.open("wb") as handle:
            while chunk := response.read(1 << 20):
                size += len(chunk)
                if size > shard_size:
                    raise SourceError("shard-size")
                digest.update(chunk)
                handle.write(chunk)
    except SourceError:
        raise
    except OSError:
        raise SourceError("download-failed") from None
    with part.open("rb") as handle:
        head = handle.read(4)
        handle.seek(max(0, size - 4))
        tail = handle.read(4)
    verify_shard_bytes(head, tail, size, digest.hexdigest(),
                       expected_size=shard_size,
                       expected_sha256=shard_sha256)
    part.replace(destination)
    return destination


def _verify_file(path: pathlib.Path, shard: tuple = SHARDS[0]) -> None:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        head = handle.read(4)
        digest.update(head)
        size += len(head)
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
            size += len(chunk)
        handle.seek(max(0, size - 4))
        tail = handle.read(4)
    verify_shard_bytes(head, tail, size, digest.hexdigest(),
                       expected_size=shard[1], expected_sha256=shard[2])


def _slug(value: Any, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
    return slug or fallback


def select_documents(rows: Iterable[dict], *,
                     target: int = TARGET_DOCUMENTS) -> tuple[list, dict]:
    """Deterministic filtered selection with diversity caps.

    Rows are mappings with collection/open_type/license/language/
    token_count/text. Returns (kept, aggregate counters). Kept rows
    carry source/category/language/license/text only.
    """
    counters: collections.Counter = collections.Counter()
    kept: list[dict] = []
    seen_hashes: set[str] = set()
    by_source: collections.Counter = collections.Counter()
    by_category: collections.Counter = collections.Counter()
    by_language: collections.Counter = collections.Counter()
    source_cap = max(1, int(target * MAX_SOURCE_SHARE))
    category_cap = max(1, int(target * MAX_CATEGORY_SHARE))
    english_cap = max(1, int(target * MAX_ENGLISH_SHARE))
    for row in rows:
        if len(kept) >= target:
            break
        counters["rows_scanned"] += 1
        if not license_allowed(row.get("license")):
            counters["excluded_license"] += 1
            continue
        language = LANGUAGE_MAP.get(
            str(row.get("language") or "").strip().lower())
        if language is None:
            counters["excluded_language"] += 1
            continue
        meta_tokens = row.get("token_count")
        if type(meta_tokens) is not int \
                or not MIN_META_TOKENS <= meta_tokens <= MAX_META_TOKENS:
            counters["excluded_meta_tokens"] += 1
            continue
        source = _slug(row.get("collection"), "unknown-collection")
        category = _slug(row.get("open_type"), "unknown-category")
        if by_source[source] >= source_cap:
            counters["excluded_source_cap"] += 1
            continue
        if by_category[category] >= category_cap:
            counters["excluded_category_cap"] += 1
            continue
        if language == "en" and by_language["en"] >= english_cap:
            counters["excluded_english_cap"] += 1
            continue
        text = row.get("text")
        if not isinstance(text, str) or not text.strip():
            counters["excluded_empty"] += 1
            continue
        tokens = _TOKEN_RE.findall(text.lower())
        if not MIN_TEXT_TOKENS <= len(tokens) <= MAX_TEXT_TOKENS:
            counters["excluded_text_tokens"] += 1
            continue
        excluded = scan_excluded(text)
        if excluded:
            counters[f"excluded_{excluded}"] += 1
            continue
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if digest in seen_hashes:
            counters["excluded_exact_duplicate"] += 1
            continue
        seen_hashes.add(digest)
        by_source[source] += 1
        by_category[category] += 1
        by_language[language] += 1
        kept.append({
            "source": source, "category": category,
            "language": language,
            "license": str(row["license"]).strip(),
            "text": text,
        })
    counters["kept_before_near_dup"] = len(kept)
    kept, removed = _drop_near_duplicates(kept)
    counters["excluded_near_duplicate"] = removed
    counters["kept"] = len(kept)
    return kept, dict(counters)


def _drop_near_duplicates(kept: list[dict]) -> tuple[list[dict], int]:
    """Drop later docs in a shingle-Jaccard >= 0.8 pair (intake dedup)."""
    sets = [set(shingle_hashes(doc["text"])) for doc in kept]
    index: dict[int, list[int]] = collections.defaultdict(list)
    for i, shingles in enumerate(sets):
        for shingle in shingles:
            index[shingle].append(i)
    boilerplate = max(10, len(kept) // 50)
    dropped: set[int] = set()
    checked: set[tuple[int, int]] = set()
    for posting in index.values():
        if len(posting) > boilerplate:
            continue
        for pos, i in enumerate(posting):
            if i in dropped:
                continue
            for j in posting[pos + 1:]:
                if j in dropped or (i, j) in checked:
                    continue
                checked.add((i, j))
                union = len(sets[i] | sets[j])
                if union and len(sets[i] & sets[j]) / union \
                        >= NEAR_DUP_JACCARD:
                    dropped.add(j)
    return [doc for i, doc in enumerate(kept) if i not in dropped], \
        len(dropped)


def _parquet_rows(shard: pathlib.Path) -> Iterable[dict]:
    try:
        import pyarrow.parquet as pq
    except ImportError:
        raise SourceError("pyarrow-missing") from None
    parquet = pq.ParquetFile(shard)
    columns = ["collection", "open_type", "license", "language",
               "token_count", "text"]
    for batch in parquet.iter_batches(batch_size=512, columns=columns):
        yield from batch.to_pylist()


def build_public_corpus(out_dir: pathlib.Path, *,
                        target: int = TARGET_DOCUMENTS,
                        today: datetime.date | None = None) -> dict:
    """Download (if needed), select, intake and validate; aggregate only."""
    today = today or datetime.date.today()
    out_dir.mkdir(parents=True, exist_ok=True)
    shard_files = [download_shard(
        out_dir / pathlib.Path(path).name, (path, size, sha256))
        for path, size, sha256 in SHARDS]
    rows = (row for shard_file in shard_files
            for row in _parquet_rows(shard_file))
    kept, counters = select_documents(rows, target=target)
    shards_meta = [{"path": path, "size": size, "sha256": sha256}
                   for path, size, sha256 in SHARDS]
    if len(kept) < 5000:
        return {"verdict": "blocked", "code": "below-min-documents",
                "promotion_eligible": False, "counters": counters,
                "by_source": dict(sorted(collections.Counter(
                    d["source"] for d in kept).items())),
                "by_category": dict(sorted(collections.Counter(
                    d["category"] for d in kept).items())),
                "by_language": dict(sorted(collections.Counter(
                    d["language"] for d in kept).items())),
                "dataset": DATASET, "revision": REVISION,
                "shards": shards_meta}
    docs_root = out_dir / "docs"
    by_source: dict[str, list[dict]] = collections.defaultdict(list)
    licenses: dict[str, set[str]] = collections.defaultdict(set)
    for number, doc in enumerate(kept):
        relative = f"{doc['source']}/doc-{number:06d}.txt"
        path = docs_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(doc["text"], encoding="utf-8")
        licenses[doc["source"]].add(doc["license"])
        by_source[doc["source"]].append({
            "path": relative, "category": doc["category"],
            "language": doc["language"],
            "collected_at": today.isoformat()})
    declaration = {
        "corpus_id": f"aurix-public-common-corpus-{today:%Y-%m}",
        "synthetic": False,
        "corpus_role": "public-shadow",
        "controller": "AURIX maintainer (public shadow corpus; "
                      "definitive controller naming pending)",
        "rights_channel": ORIGIN,
        "retention_days_after_decision": 90,
        "created_at": today.isoformat(),
        "sources": [{
            "source": source,
            "consent_basis": "public-license",
            "license_or_consent_ref": (
                f"{DATASET}@{REVISION} per-document license in "
                f"{sorted(licenses[source])}"),
            "collected_at": today.isoformat(),
            "origin": ORIGIN,
            "files": files,
        } for source, files in sorted(by_source.items())],
        "revocations": [],
    }
    (out_dir / "declaration.json").write_text(
        json.dumps(declaration, ensure_ascii=False, sort_keys=True),
        encoding="utf-8")
    manifest = build_manifest(declaration, docs_root)
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True),
        encoding="utf-8")
    report = validate_consented_manifest(manifest)
    aggregate = {
        "verdict": report["verdict"],
        "kill_criteria": report["kill_criteria"],
        "promotion_eligible": False,
        "promotion_blocked_reason": (
            "public shadow corpus: not maintainer real use, no judged "
            "queries/qrels (REAL_CORPUS_PROMOTION_SPEC section 1)"),
        "validator_promotion_eligible_arithmetic":
            report["promotion_eligible"],
        "corpus_role": report.get("corpus_role"),
        "metrics": report["metrics"],
        "counters": counters,
        "by_source": dict(sorted(collections.Counter(
            d["source"] for d in kept).items())),
        "by_category": dict(sorted(collections.Counter(
            d["category"] for d in kept).items())),
        "by_language": dict(sorted(collections.Counter(
            d["language"] for d in kept).items())),
        "by_license": dict(sorted(collections.Counter(
            d["license"] for d in kept).items())),
        "dataset": DATASET,
        "revision": REVISION,
        "shards": shards_meta,
        "collected_at": today.isoformat(),
    }
    (out_dir / "aggregate.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, sort_keys=True,
                   indent=2),
        encoding="utf-8")
    return aggregate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True,
                        help="local directory outside the repo")
    parser.add_argument("--target", type=int, default=TARGET_DOCUMENTS)
    args = parser.parse_args(argv)
    try:
        aggregate = build_public_corpus(
            pathlib.Path(args.out), target=args.target)
    except SourceError as exc:
        print(json.dumps({"verdict": "refused", "code": str(exc),
                          "promotion_eligible": False}))
        return 2
    print(json.dumps(aggregate, ensure_ascii=False, sort_keys=True))
    return 0 if aggregate["verdict"] == "pass" else 2


if __name__ == "__main__":
    sys.exit(main())
