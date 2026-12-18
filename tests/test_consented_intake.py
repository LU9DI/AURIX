"""Synthetic-fixture tests for consented-corpus local intake.

All documents here are synthetic and labeled as such; nothing in
this file is a real corpus or consent evidence.
"""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from aurix.evaluation.consented_corpus import validate_consented_manifest
from aurix.evaluation.consented_intake import IntakeError, build_manifest

SENTINEL = "sentinelaconteudosecretoxyz"


def _doc_text(seed: int, tokens: int = 60) -> str:
    return " ".join(f"palavra{seed}x{i}" for i in range(tokens)) \
        + f" {SENTINEL}{seed}"


def _fixture(tmp_path: pathlib.Path, per_source: int = 3):
    """3 sources x per_source docs, 4 categories, synthetic."""
    categories = ["notas", "manual", "faq", "registro"]
    sources = []
    for s in range(3):
        files = []
        for d in range(per_source):
            rel = f"fonte{s}/doc{d}.txt"
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_doc_text(s * 100 + d), encoding="utf-8")
            files.append({"path": rel,
                          "category": categories[(s + d) % 4],
                          "language": "pt-BR",
                          "collected_at": "2026-12-17"})
        sources.append({
            "source": f"fonte{s}", "consent_basis": "owner",
            "license_or_consent_ref": "",
            "collected_at": "2026-12-17",
            "origin": "local:maintainer-supplied", "files": files})
    declaration = {
        "corpus_id": "sintetico-intake", "synthetic": True,
        "controller": "mantenedor", "rights_channel": "email",
        "retention_days_after_decision": 90,
        "created_at": "2026-12-18", "sources": sources,
        "revocations": []}
    return declaration


def test_builds_manifest_without_content_or_paths(tmp_path):
    manifest = build_manifest(_fixture(tmp_path), tmp_path)
    blob = json.dumps(manifest)
    assert SENTINEL not in blob
    assert ".txt" not in blob and str(tmp_path) not in blob
    assert len(manifest["documents"]) == 9
    assert manifest["synthetic"] is True
    doc = manifest["documents"][0]
    assert doc["token_count"] == 61 and doc["shingle_hashes"]


def test_deterministic_ids_and_order(tmp_path):
    decl = _fixture(tmp_path)
    first = build_manifest(copy.deepcopy(decl), tmp_path)
    second = build_manifest(copy.deepcopy(decl), tmp_path)
    assert first == second


def test_synthetic_manifest_never_promotion_eligible(tmp_path):
    # Below 5000 docs the validator refuses on size; synthetic also
    # blocks eligibility regardless of arithmetic.
    manifest = build_manifest(_fixture(tmp_path), tmp_path)
    report = validate_consented_manifest(manifest)
    assert report["promotion_eligible"] is False
    assert "below-min-documents" in report["kill_criteria"]


def test_synthetic_must_be_declared(tmp_path):
    decl = _fixture(tmp_path)
    decl["synthetic"] = "sim"
    with pytest.raises(IntakeError, match="synthetic-undeclared"):
        build_manifest(decl, tmp_path)


def test_missing_consent_ref_refused(tmp_path):
    decl = _fixture(tmp_path)
    decl["sources"][0]["consent_basis"] = "explicit-consent"
    with pytest.raises(IntakeError, match="consent-ref"):
        build_manifest(decl, tmp_path)


def test_invalid_consent_basis_refused(tmp_path):
    decl = _fixture(tmp_path)
    decl["sources"][0]["consent_basis"] = "scraped"
    with pytest.raises(IntakeError, match="consent-basis"):
        build_manifest(decl, tmp_path)


def test_public_license_local_origin_refused(tmp_path):
    decl = _fixture(tmp_path)
    decl["sources"][0]["consent_basis"] = "public-license"
    decl["sources"][0]["license_or_consent_ref"] = "CC-BY"
    with pytest.raises(IntakeError, match="origin"):
        build_manifest(decl, tmp_path)


def test_symlink_refused(tmp_path):
    decl = _fixture(tmp_path)
    target = tmp_path / "fonte0" / "doc0.txt"
    link = tmp_path / "fonte0" / "link.txt"
    link.symlink_to(target)
    decl["sources"][0]["files"][0]["path"] = "fonte0/link.txt"
    with pytest.raises(IntakeError, match="file-symlink"):
        build_manifest(decl, tmp_path)


def test_path_escape_refused(tmp_path):
    decl = _fixture(tmp_path)
    outside = tmp_path.parent / "fora.txt"
    outside.write_text(_doc_text(999), encoding="utf-8")
    decl["sources"][0]["files"][0]["path"] = "../fora.txt"
    with pytest.raises(IntakeError, match="file-outside-root"):
        build_manifest(decl, tmp_path)


def test_non_utf8_refused(tmp_path):
    decl = _fixture(tmp_path)
    (tmp_path / "fonte0" / "doc0.txt").write_bytes(b"\xff\xfe\x00bin")
    with pytest.raises(IntakeError, match="file-not-utf8"):
        build_manifest(decl, tmp_path)


def test_empty_file_refused(tmp_path):
    decl = _fixture(tmp_path)
    (tmp_path / "fonte0" / "doc0.txt").write_text("  \n", "utf-8")
    with pytest.raises(IntakeError, match="file-empty"):
        build_manifest(decl, tmp_path)


def test_exact_duplicate_in_source_refused(tmp_path):
    decl = _fixture(tmp_path)
    dup = tmp_path / "fonte0" / "doc1.txt"
    dup.write_text((tmp_path / "fonte0" / "doc0.txt")
                   .read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(IntakeError, match="duplicate-in-source"):
        build_manifest(decl, tmp_path)


def test_missing_file_refused_without_path_leak(tmp_path):
    decl = _fixture(tmp_path)
    decl["sources"][0]["files"][0]["path"] = "fonte0/ausente.txt"
    with pytest.raises(IntakeError) as excinfo:
        build_manifest(decl, tmp_path)
    assert "ausente" not in str(excinfo.value)


def test_shape_and_retention_refused(tmp_path):
    decl = _fixture(tmp_path)
    decl["extra"] = 1
    with pytest.raises(IntakeError, match="shape"):
        build_manifest(decl, tmp_path)
    decl = _fixture(tmp_path)
    decl["retention_days_after_decision"] = 0
    with pytest.raises(IntakeError, match="retention"):
        build_manifest(decl, tmp_path)
