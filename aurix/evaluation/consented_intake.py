"""Local intake: maintainer files -> consented-corpus manifest.

Reads a local declaration (sources with consent basis + files per
source) and emits only the manifest validated by
``consented_corpus``: hashes, shingle hashes and token counts.
Document content and file paths never enter the manifest, and
error messages carry stable codes only -- no paths, no content.
Document ids are deterministic (source + content-hash prefix), so
re-running intake on the same files reproduces the same manifest
and revocations keep referring to the same ids.

Fail-closed: symlinks, files escaping the declared root, non-UTF8
or empty files, invalid consent basis, a missing consent/license
ref (except ``owner``), and exact duplicates within a source are
refused. This builds no corpus and proves no consent; it only
removes the manual step between local files and the declared
manifest. ``synthetic`` must be declared explicitly in the intake
declaration and is copied verbatim -- synthetic stays ineligible.

CLI: ``python -m aurix.evaluation.consented_intake DECL.json ROOT``
prints the manifest JSON; exit 0 = built, 2 = refused.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import re
import sys
from typing import Any
from urllib.parse import urlparse

from aurix.evaluation.consented_corpus import (
    CONSENT_BASES,
    CORPUS_ROLES,
    PURPOSE,
    REQUIRED_EXCLUSIONS,
    shingle_hashes,
)

_TOKEN_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
_DECL_KEYS = {"corpus_id", "synthetic", "controller", "rights_channel",
              "retention_days_after_decision", "created_at",
              "sources", "revocations"}
_DECL_OPTIONAL = {"corpus_role"}
_SOURCE_KEYS = {"source", "consent_basis", "license_or_consent_ref",
                "collected_at", "origin", "files"}
_FILE_KEYS = {"path", "category", "language", "collected_at"}


class IntakeError(ValueError):
    """Refusal with a stable code; never carries path or content."""


def _date(value: Any) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_origin(src: dict) -> None:
    origin = src["origin"]
    if origin == "local:maintainer-supplied":
        if src["consent_basis"] == "public-license":
            raise IntakeError("origin")
        return
    if isinstance(origin, str):
        parsed = urlparse(origin)
        if parsed.scheme == "https" and parsed.hostname \
                and not parsed.username and not parsed.password:
            return
    raise IntakeError("origin")


def _read_document(root: pathlib.Path, rel: Any) -> str:
    if not _nonempty_str(rel) or pathlib.PurePosixPath(rel).is_absolute():
        raise IntakeError("file-path")
    candidate = root / rel
    if candidate.is_symlink():
        raise IntakeError("file-symlink")
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        raise IntakeError("file-missing") from None
    if root not in resolved.parents:
        raise IntakeError("file-outside-root")
    if not resolved.is_file():
        raise IntakeError("file-missing")
    try:
        return resolved.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise IntakeError("file-not-utf8") from None
    except OSError:
        raise IntakeError("file-missing") from None


def build_manifest(declaration: Any, root: str | pathlib.Path) -> dict:
    """Build the manifest dict or raise IntakeError (code only)."""
    if not isinstance(declaration, dict) \
            or not _DECL_KEYS <= set(declaration) \
            or set(declaration) - _DECL_KEYS - _DECL_OPTIONAL:
        raise IntakeError("shape")
    if declaration.get("corpus_role", "public-shadow") \
            not in CORPUS_ROLES:
        raise IntakeError("corpus-role")
    if not isinstance(declaration["synthetic"], bool):
        raise IntakeError("synthetic-undeclared")
    for field in ("corpus_id", "controller", "rights_channel"):
        if not _nonempty_str(declaration[field]):
            raise IntakeError(f"missing-{field}")
    retention = declaration["retention_days_after_decision"]
    if type(retention) is not int or not 1 <= retention <= 365:
        raise IntakeError("retention")
    created = _date(declaration["created_at"])
    if created is None or created > datetime.date.today():
        raise IntakeError("created-at")
    if not isinstance(declaration["revocations"], list):
        raise IntakeError("revocations")
    root_path = pathlib.Path(root).resolve()
    if not root_path.is_dir():
        raise IntakeError("root-missing")

    raw_sources = declaration["sources"]
    if not isinstance(raw_sources, list) or not raw_sources:
        raise IntakeError("sources")
    sources: list[dict] = []
    documents: list[dict] = []
    seen_sources: set[str] = set()
    for src in raw_sources:
        if not isinstance(src, dict) or set(src) != _SOURCE_KEYS:
            raise IntakeError("source-shape")
        name = src["source"]
        if not _nonempty_str(name) or name in seen_sources:
            raise IntakeError("source-name")
        seen_sources.add(name)
        if src["consent_basis"] not in CONSENT_BASES:
            raise IntakeError("consent-basis")
        if src["consent_basis"] != "owner" \
                and not _nonempty_str(src["license_or_consent_ref"]):
            raise IntakeError("consent-ref")
        src_collected = _date(src["collected_at"])
        if src_collected is None or src_collected > created:
            raise IntakeError("source-collected-at")
        _check_origin(src)
        files = src["files"]
        if not isinstance(files, list) or not files:
            raise IntakeError("source-files")
        seen_hashes: set[str] = set()
        for entry in files:
            if not isinstance(entry, dict) or set(entry) != _FILE_KEYS:
                raise IntakeError("file-shape")
            if not _nonempty_str(entry["category"]) \
                    or not _nonempty_str(entry["language"]):
                raise IntakeError("file-shape")
            collected = _date(entry["collected_at"])
            if collected is None or collected > created:
                raise IntakeError("file-collected-at")
            text = _read_document(root_path, entry["path"])
            tokens = _TOKEN_RE.findall(text.lower())
            if not tokens:
                raise IntakeError("file-empty")
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if digest in seen_hashes:
                raise IntakeError("duplicate-in-source")
            seen_hashes.add(digest)
            documents.append({
                "id": f"{name}:{digest[:16]}",
                "source": name,
                "language": entry["language"],
                "category": entry["category"],
                "collected_at": entry["collected_at"],
                "content_sha256": digest,
                "token_count": len(tokens),
                "shingle_hashes": shingle_hashes(text),
            })
        sources.append({key: src[key] for key in
                        ("source", "consent_basis",
                         "license_or_consent_ref", "collected_at",
                         "origin")})
    documents.sort(key=lambda d: d["id"])
    return {
        "version": 1,
        "kind": "aurix-consented-corpus",
        "corpus_id": declaration["corpus_id"],
        "synthetic": declaration["synthetic"],
        # Absent role stamps public-shadow: never real-use by default.
        "corpus_role": declaration.get("corpus_role", "public-shadow"),
        "purpose": PURPOSE,
        "controller": declaration["controller"],
        "rights_channel": declaration["rights_channel"],
        "retention_days_after_decision": retention,
        "created_at": declaration["created_at"],
        "sources": sources,
        "exclusions": sorted(REQUIRED_EXCLUSIONS),
        "revocations": declaration["revocations"],
        "documents": documents,
    }


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(json.dumps({"verdict": "refused",
                          "code": "usage"}))
        return 2
    try:
        declaration = json.loads(
            pathlib.Path(args[0]).read_text(encoding="utf-8"))
        manifest = build_manifest(declaration, args[1])
    except IntakeError as exc:
        print(json.dumps({"verdict": "refused", "code": str(exc)}))
        return 2
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        print(json.dumps({"verdict": "refused",
                          "code": "declaration-unreadable"}))
        return 2
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
