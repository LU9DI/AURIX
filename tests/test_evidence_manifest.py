"""evidence_manifest/v1 sole gatekeeper: pass/restrictions/blocked.

ALL fixtures are SYNTHETIC, generated in-test. The ``pass`` path
flips ``synthetic`` to False only inside the fixture to exercise
the arithmetic -- that creates no corpus and no evidence; no real
corpus exists yet and the honest current verdict is ``blocked``.
"""

import copy
import hashlib
import json

import pytest

from aurix.evaluation.consented_corpus import shingle_hashes
from aurix.evaluation.evidence_manifest import (
    EvidenceManifestError,
    build_evidence_manifest,
    corpus_manifest_sha256,
    main,
    validate_evidence_manifest,
)

_SOURCES = [
    {"source": "synthetic-owner-notes", "consent_basis": "owner",
     "license_or_consent_ref": "owner-declared",
     "collected_at": "2026-12-01",
     "origin": "local:maintainer-supplied"},
    {"source": "synthetic-consented-mail",
     "consent_basis": "explicit-consent",
     "license_or_consent_ref": "consent-registry-fixture-1",
     "collected_at": "2026-12-01",
     "origin": "local:maintainer-supplied"},
    {"source": "synthetic-public-docs",
     "consent_basis": "public-license",
     "license_or_consent_ref": "CC-BY-4.0",
     "collected_at": "2026-12-01",
     "origin": "https://example.org/synthetic-dataset"},
    {"source": "synthetic-contract-docs", "consent_basis": "contract",
     "license_or_consent_ref": "contract-fixture-1",
     "collected_at": "2026-12-01",
     "origin": "local:maintainer-supplied"},
]
_CATEGORIES = ["notas", "projetos", "financas", "tecnico", "pessoal"]
_CACHE = {}


def _corpus(n=5000, synthetic=False):
    if n not in _CACHE:
        docs = []
        for i in range(n):
            text = " ".join(f"termo{(i * 31 + j * 7) % 997}"
                            for j in range(120))
            docs.append({
                "id": f"synthetic-doc-{i}",
                "source": _SOURCES[i % len(_SOURCES)]["source"],
                "language": "pt-BR" if i % 2 else "en",
                "category": _CATEGORIES[i % len(_CATEGORIES)],
                "collected_at": "2026-12-02",
                "content_sha256": hashlib.sha256(
                    f"synthetic-{i}".encode()).hexdigest(),
                "token_count": 120,
                "shingle_hashes": shingle_hashes(text),
            })
        _CACHE[n] = {
            "version": 1, "kind": "aurix-consented-corpus",
            "corpus_id": "synthetic-fixture-not-real",
            "synthetic": True,
            "purpose": "retrieval promotion measurement only",
            "controller": "fixture-controller",
            "rights_channel": "fixture-channel",
            "retention_days_after_decision": 90,
            "created_at": "2026-12-10",
            "sources": copy.deepcopy(_SOURCES),
            "exclusions": ["sensitive", "minors", "secrets",
                           "third-party-no-consent"],
            "revocations": [],
            "documents": docs,
        }
    corpus = copy.deepcopy(_CACHE[n])
    corpus["synthetic"] = synthetic
    corpus["corpus_role"] = "real-use"
    return corpus


def _evidence(corpus, **overrides):
    evidence = {
        "variant_type": "additive-rescue",
        "corpus_id": corpus["corpus_id"],
        "corpus_manifest_sha256": corpus_manifest_sha256(corpus),
        "dev_queries": 300, "held_out_queries": 600,
        "variant_fired": 80, "baseline_failures": 100,
        "primary_delta": 0.03, "primary_delta_ci95_low": 0.005,
        "sign_test_p": 0.001, "regressions": 0,
        "baseline_passing": 500, "non_fired_identical_share": 1.0,
        "empty_rate_delta": 0.0, "p95_ms": 40.0,
        "baseline_p95_ms": 38.0,
        "subgroups": [{"queries": 200, "primary_delta": 0.01},
                      {"queries": 100, "primary_delta": 0.0}],
    }
    evidence.update(overrides)
    return evidence


def _manifest(corpus=None, evidence="bound", **overrides):
    corpus = _corpus() if corpus is None else corpus
    manifest = {
        "schema": "evidence_manifest/v1",
        "feature": "rerank-bands",
        "corpus_manifest": corpus,
        "promotion_evidence": (_evidence(corpus)
                               if evidence == "bound" else evidence),
    }
    manifest.update(overrides)
    return manifest


def test_pass_clean_is_recommendation_not_activation():
    result = validate_evidence_manifest(_manifest())
    assert result["verdict"] == "pass", result["blockers"]
    assert result["restrictions"] == []
    assert result["feature_release"] == \
        "eligible-for-maintainer-decision"
    assert result["promotion_decision"] == \
        "maintainer (not automatic)"


def test_pass_with_restrictions_derived_not_declared():
    corpus = _corpus()
    for doc in corpus["documents"]:
        doc["language"] = "pt-BR"
    evidence = _evidence(
        corpus, variant_type="rerank", regressions=2, p95_ms=45.0,
        subgroups=[{"queries": 200, "primary_delta": 0.01},
                   {"queries": 30, "primary_delta": -0.05}])
    result = validate_evidence_manifest(
        _manifest(corpus, evidence))
    assert result["verdict"] == "pass_with_restrictions"
    assert set(result["restrictions"]) == {
        "single-language", "subgroup-unmeasured",
        "regressions-present", "p95-above-baseline-plus-10pct"}


def test_no_evidence_blocks_and_holds_feature():
    result = validate_evidence_manifest(_manifest(evidence=None))
    assert result["verdict"] == "blocked"
    assert result["blockers"] == ["promotion-evidence-missing"]
    assert result["feature_release"] == "hold"


def test_synthetic_corpus_blocks_even_with_evidence():
    result = validate_evidence_manifest(
        _manifest(_corpus(synthetic=True)))
    assert result["verdict"] == "blocked"
    assert "corpus-synthetic" in result["blockers"]


def test_below_5000_blocks():
    result = validate_evidence_manifest(_manifest(_corpus(40)))
    assert result["verdict"] == "blocked"
    assert "corpus-refused" in result["blockers"]
    assert "below-min-documents" in \
        result["corpus"]["kill_criteria"]


def test_shape_schema_and_declared_report_block():
    for bad in (None, [], {}, _manifest(schema="evidence_manifest/v2"),
                _manifest(extra="x")):
        result = validate_evidence_manifest(bad)
        assert result["verdict"] == "blocked", bad
    declared = _manifest()
    declared["corpus_report"] = {"promotion_eligible": True}
    assert validate_evidence_manifest(declared)["blockers"] == \
        ["shape"]


def test_invalid_feature_and_missing_corpus_block():
    for feature in ("", "has space", "../etc/passwd", None, 7):
        result = validate_evidence_manifest(
            _manifest(feature=feature))
        assert result["verdict"] == "blocked"
        assert "feature" in result["blockers"]
    result = validate_evidence_manifest(
        _manifest(corpus_manifest=None))
    assert "corpus-manifest-missing" in result["blockers"]


def test_evidence_shape_blocks():
    corpus = _corpus()
    unknown = _evidence(corpus, surprise=1)
    missing = _evidence(corpus)
    del missing["sign_test_p"]
    for evidence in (unknown, missing, "evidence", 42):
        result = validate_evidence_manifest(
            _manifest(corpus, evidence))
        assert result["verdict"] == "blocked"
        assert "promotion-evidence-shape" in result["blockers"]


def test_corpus_binding_blocks_swap_and_tamper():
    corpus = _corpus()
    wrong_id = _evidence(corpus, corpus_id="other-corpus")
    result = validate_evidence_manifest(_manifest(corpus, wrong_id))
    assert "corpus-binding" in result["blockers"]
    evidence = _evidence(corpus)
    corpus["documents"][0]["token_count"] = 121  # tamper post-measure
    result = validate_evidence_manifest(_manifest(corpus, evidence))
    assert result["verdict"] == "blocked"
    assert "corpus-binding" in result["blockers"]


def test_malformed_evidence_values_block():
    corpus = _corpus()
    for overrides in (
            {"primary_delta": float("nan")},
            {"p95_ms": float("inf")},
            {"dev_queries": True},
            {"held_out_queries": -1},
            {"non_fired_identical_share": 1.5},
            {"sign_test_p": 1.5},
            {"variant_type": "whatever"},
            {"subgroups": [{"queries": 50}]},
            {"subgroups": "none"}):
        result = validate_evidence_manifest(
            _manifest(corpus, _evidence(corpus, **overrides)))
        assert result["verdict"] == "blocked", overrides
        assert result["feature_release"] == "hold"


def test_gate_not_met_blocks_with_criteria():
    corpus = _corpus()
    result = validate_evidence_manifest(_manifest(
        corpus, _evidence(corpus, held_out_queries=599)))
    assert result["verdict"] == "blocked"
    assert result["blockers"] == ["gate-not-met"]
    assert result["gate"]["criteria"][
        "held_out_queries_at_least_600"] is False


def _declaration():
    return {
        "corpus_id": "synthetic-intake-fixture", "synthetic": True,
        "controller": "fixture-controller",
        "rights_channel": "fixture-channel",
        "retention_days_after_decision": 90,
        "created_at": "2026-12-10",
        "sources": [{
            "source": "synthetic-owner-notes",
            "consent_basis": "owner",
            "license_or_consent_ref": "owner-declared",
            "collected_at": "2026-12-01",
            "origin": "local:maintainer-supplied",
            "files": [{"path": "doc1.txt", "category": "notas",
                       "language": "pt-BR",
                       "collected_at": "2026-12-02"}],
        }],
        "revocations": [],
    }


def test_build_from_intake_stamps_binding_and_stays_blocked(tmp_path):
    (tmp_path / "doc1.txt").write_text(
        "sentinela-conteudo " + "palavra " * 60, encoding="utf-8")
    manifest = build_evidence_manifest(
        "rerank-bands", _declaration(), tmp_path,
        promotion_evidence={"variant_type": "rerank"})
    blob = json.dumps(manifest)
    assert "sentinela-conteudo" not in blob
    assert "doc1.txt" not in blob
    evidence = manifest["promotion_evidence"]
    assert evidence["corpus_id"] == "synthetic-intake-fixture"
    assert evidence["corpus_manifest_sha256"] == \
        corpus_manifest_sha256(manifest["corpus_manifest"])
    result = validate_evidence_manifest(manifest)
    assert result["verdict"] == "blocked"  # synthetic + below 5000
    assert result["feature_release"] == "hold"


def test_build_refuses_binding_mismatch_and_bad_feature(tmp_path):
    (tmp_path / "doc1.txt").write_text("palavra " * 60,
                                       encoding="utf-8")
    with pytest.raises(EvidenceManifestError, match="corpus-binding"):
        build_evidence_manifest(
            "rerank-bands", _declaration(), tmp_path,
            promotion_evidence={"corpus_id": "other"})
    with pytest.raises(EvidenceManifestError, match="feature"):
        build_evidence_manifest("bad feature", _declaration(),
                                tmp_path)


def test_report_never_echoes_ids_or_refs():
    blob = json.dumps(validate_evidence_manifest(_manifest()))
    assert "synthetic-doc-0" not in blob
    assert "consent-registry-fixture-1" not in blob


def test_cli_exit_codes(tmp_path, capsys):
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(_manifest()))
    assert main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "pass"
    corpus = _corpus()
    path.write_text(json.dumps(_manifest(
        corpus, _evidence(corpus, subgroups=[
            {"queries": 30, "primary_delta": 0.0}]))))
    assert main([str(path)]) == 3
    capsys.readouterr()
    path.write_text(json.dumps(_manifest(evidence=None)))
    assert main([str(path)]) == 2
    capsys.readouterr()
    assert main([str(tmp_path / "missing.json")]) == 2
