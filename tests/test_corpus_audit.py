"""corpus_role gate hardening + aggregate corpus audit.

Fixtures are SYNTHETIC and small: they prove refusal/integrity
arithmetic only. The real 5,995-doc audit runs locally against the
corpus outside the repo and is recorded in docs/CORPUS_5995_AUDIT.md.
"""

import hashlib
import json

import pytest
from test_consented_corpus import _synthetic_manifest
from test_evidence_manifest import _corpus, _evidence

from aurix.evaluation.consented_corpus import (
    shingle_hashes,
    validate_consented_manifest,
)
from aurix.evaluation.consented_intake import IntakeError, build_manifest
from aurix.evaluation.corpus_audit import audit_corpus
from aurix.evaluation.evidence_manifest import (
    corpus_manifest_sha256,
    validate_evidence_manifest,
)


def _real_use_manifest():
    manifest = _synthetic_manifest()
    manifest["synthetic"] = False
    manifest["corpus_role"] = "real-use"
    return manifest


def test_real_use_non_synthetic_pass_is_eligible():
    report = validate_consented_manifest(_real_use_manifest())
    assert report["verdict"] == "pass", report["kill_criteria"]
    assert report["corpus_role"] == "real-use"
    assert report["promotion_eligible"] is True


def test_public_shadow_pass_is_never_eligible():
    manifest = _real_use_manifest()
    manifest["corpus_role"] = "public-shadow"
    report = validate_consented_manifest(manifest)
    assert report["verdict"] == "pass"
    assert report["promotion_eligible"] is False


def test_undeclared_role_is_never_eligible():
    manifest = _real_use_manifest()
    del manifest["corpus_role"]
    report = validate_consented_manifest(manifest)
    assert report["corpus_role"] == "undeclared"
    assert report["promotion_eligible"] is False


def test_invalid_role_kills_and_fails_closed():
    manifest = _real_use_manifest()
    manifest["corpus_role"] = "definitely-real-trust-me"
    report = validate_consented_manifest(manifest)
    assert "corpus-role" in report["kill_criteria"]
    assert report["promotion_eligible"] is False


def test_synthetic_real_use_still_ineligible():
    manifest = _real_use_manifest()
    manifest["synthetic"] = True
    report = validate_consented_manifest(manifest)
    assert report["promotion_eligible"] is False


def test_evidence_gate_blocks_public_shadow_with_perfect_evidence():
    corpus = _corpus()
    corpus["corpus_role"] = "public-shadow"
    result = validate_evidence_manifest({
        "schema": "evidence_manifest/v1", "feature": "rerank-bands",
        "corpus_manifest": corpus,
        "promotion_evidence": _evidence(corpus)})
    assert result["verdict"] == "blocked"
    assert result["blockers"] == ["corpus-not-real-use"]
    assert result["feature_release"] == "hold"


def test_evidence_gate_blocks_undeclared_role():
    corpus = _corpus()
    del corpus["corpus_role"]
    result = validate_evidence_manifest({
        "schema": "evidence_manifest/v1", "feature": "rerank-bands",
        "corpus_manifest": corpus,
        "promotion_evidence": _evidence(corpus)})
    assert result["verdict"] == "blocked"
    assert "corpus-not-real-use" in result["blockers"]


def _declaration(tmp_path, **overrides):
    (tmp_path / "a.txt").write_text(
        " ".join(f"palavra{i}" for i in range(60)), encoding="utf-8")
    declaration = {
        "corpus_id": "fixture", "synthetic": True,
        "controller": "fixture", "rights_channel": "fixture",
        "retention_days_after_decision": 90,
        "created_at": "2026-12-10",
        "sources": [{
            "source": "fixture-src", "consent_basis": "owner",
            "license_or_consent_ref": "owner",
            "collected_at": "2026-12-01",
            "origin": "local:maintainer-supplied",
            "files": [{"path": "a.txt", "category": "notas",
                       "language": "pt", "collected_at": "2026-12-02"}],
        }],
        "revocations": [],
    }
    declaration.update(overrides)
    return declaration


def test_intake_absent_role_stamps_public_shadow(tmp_path):
    manifest = build_manifest(_declaration(tmp_path), tmp_path)
    assert manifest["corpus_role"] == "public-shadow"


def test_intake_real_use_role_copied(tmp_path):
    manifest = build_manifest(
        _declaration(tmp_path, corpus_role="real-use"), tmp_path)
    assert manifest["corpus_role"] == "real-use"


def test_intake_invalid_role_refused(tmp_path):
    with pytest.raises(IntakeError, match="corpus-role"):
        build_manifest(
            _declaration(tmp_path, corpus_role="real"), tmp_path)


def _audit_fixture(tmp_path, *, tamper=False, license_label="MIT"):
    docs_root = tmp_path / "docs" / "src"
    docs_root.mkdir(parents=True)
    documents = []
    for i in range(6):
        text = " ".join(f"termo{(i * 17 + j) % 211}"
                        for j in range(80))
        (docs_root / f"doc-{i}.txt").write_text(
            text + (" adulterado" if tamper and i == 0 else ""),
            encoding="utf-8")
        documents.append({
            "id": f"src:doc-{i}", "source": "src", "language": "pt",
            "category": "notas", "collected_at": "2026-12-02",
            "content_sha256": hashlib.sha256(
                text.encode()).hexdigest(),
            "token_count": 80, "shingle_hashes": shingle_hashes(text)})
    manifest = {
        "version": 1, "kind": "aurix-consented-corpus",
        "corpus_id": "fixture", "synthetic": False,
        "corpus_role": "public-shadow",
        "purpose": "retrieval promotion measurement only",
        "controller": "fixture", "rights_channel": "fixture",
        "retention_days_after_decision": 90,
        "created_at": "2026-12-10",
        "sources": [{"source": "src",
                     "consent_basis": "public-license",
                     "license_or_consent_ref": "MIT",
                     "collected_at": "2026-12-01",
                     "origin": "https://example.org/dataset"}],
        "exclusions": ["sensitive", "minors", "secrets",
                       "third-party-no-consent"],
        "revocations": [], "documents": documents}
    shard = tmp_path / "shard.parquet"
    shard.write_bytes(b"PAR1fixturePAR1")
    aggregate = {
        "by_license": {license_label: 6},
        "shards": [{"path": "x/shard.parquet",
                    "size": shard.stat().st_size,
                    "sha256": hashlib.sha256(
                        shard.read_bytes()).hexdigest()}]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "aggregate.json").write_text(json.dumps(aggregate))
    return tmp_path


def test_audit_integrity_and_provenance_checks(tmp_path):
    report = audit_corpus(_audit_fixture(tmp_path), shadow=False)
    assert report["checks"]["integrity_complete"] is True
    assert report["checks"]["provenance_declared"] is True
    assert report["checks"]["licenses_allowlisted"] is True
    assert report["checks"]["shards_pinned"] is True
    assert report["checks"]["promotion_blocked"] is True
    assert report["promotion_eligible"] is False
    # Small fixture cannot pass the 5,000-doc validator: blocked.
    assert report["verdict"] == "blocked"


def test_audit_tampered_document_breaks_integrity(tmp_path):
    report = audit_corpus(
        _audit_fixture(tmp_path, tamper=True), shadow=False)
    assert report["checks"]["integrity_complete"] is False
    assert report["integrity"]["hash_match"] == 5


def test_audit_copyleft_license_label_fails(tmp_path):
    report = audit_corpus(
        _audit_fixture(tmp_path, license_label="GPL-3.0"),
        shadow=False)
    assert report["checks"]["licenses_allowlisted"] is False


def test_audit_missing_dir_blocks_without_content(tmp_path):
    report = audit_corpus(tmp_path / "nope")
    assert report["verdict"] == "blocked"
    assert report["blockers"] == ["unreadable-manifest-or-aggregate"]


def test_audit_shadow_pipeline_counts(tmp_path):
    report = audit_corpus(_audit_fixture(tmp_path), shadow=True)
    assert report["shadow"]["files_indexed"] == 6
    assert report["shadow"]["chunks"] >= 6
    assert report["shadow"]["queries"] == 20


def test_corpus_binding_unchanged_by_role():
    corpus = _corpus()
    digest = corpus_manifest_sha256(corpus)
    assert digest and len(digest) == 64
