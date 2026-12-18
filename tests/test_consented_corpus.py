"""Consented-corpus validator + section-7 gate.

ALL fixtures are SYNTHETIC, generated in-test and labelled
``synthetic: true`` where the manifest shape allows it. They prove
validator/gate arithmetic and refusal paths only. No real corpus
exists yet, none is claimed, and a synthetic pass is asserted to
stay promotion-ineligible.
"""

import copy
import hashlib
import json

from aurix.evaluation.consented_corpus import (
    MIN_DOCUMENTS,
    consented_promotion_gate,
    main,
    shingle_hashes,
    validate_consented_manifest,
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


def _synthetic_manifest(n=MIN_DOCUMENTS):
    docs = []
    for i in range(n):
        text = " ".join(f"termo{(i * 31 + j * 7) % 997}"
                        for j in range(80))
        docs.append({
            "id": f"synthetic-doc-{i}",
            "source": _SOURCES[i % len(_SOURCES)]["source"],
            "language": "pt-BR",
            "category": _CATEGORIES[i % len(_CATEGORIES)],
            "collected_at": "2026-12-02",
            "content_sha256": hashlib.sha256(
                f"synthetic-{i}".encode()).hexdigest(),
            "token_count": 80,
            "shingle_hashes": shingle_hashes(text),
        })
    return {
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


def _small():
    return _synthetic_manifest(40)


def test_synthetic_5000_passes_but_never_promotion_eligible():
    report = validate_consented_manifest(_synthetic_manifest())
    assert report["verdict"] == "pass", report["kill_criteria"]
    assert report["synthetic"] is True
    assert report["promotion_eligible"] is False
    assert report["metrics"]["documents_distinct_after_dedup"] == 5000


def test_below_5000_is_kill_even_if_otherwise_clean():
    report = validate_consented_manifest(_small())
    assert report["verdict"] == "refused"
    assert "below-min-documents" in report["kill_criteria"]


def test_revoked_document_still_present_is_kill():
    manifest = _small()
    manifest["revocations"] = [{
        "doc_id": manifest["documents"][0]["id"],
        "revoked_at": "2026-12-05", "reason_code": "withdrawn"}]
    report = validate_consented_manifest(manifest)
    assert "revoked-still-present" in report["kill_criteria"]


def test_applied_revocation_is_counted_not_killed():
    manifest = _small()
    manifest["revocations"] = [{
        "doc_id": "synthetic-doc-removed-before-intake",
        "revoked_at": "2026-12-05", "reason_code": "withdrawn"}]
    report = validate_consented_manifest(manifest)
    assert "revoked-still-present" not in report["kill_criteria"]
    assert report["metrics"]["revocations_applied"] == 1


def test_consent_mismatch_and_missing_ref_are_kills():
    manifest = _small()
    manifest["documents"][0]["consent_basis"] = "public-license"
    manifest["sources"][1]["license_or_consent_ref"] = ""
    kills = validate_consented_manifest(manifest)["kill_criteria"]
    assert "document-consent-mismatch" in kills
    assert "consent-ref" in kills


def test_public_license_with_local_origin_is_kill():
    manifest = _small()
    manifest["sources"][2]["origin"] = "local:maintainer-supplied"
    kills = validate_consented_manifest(manifest)["kill_criteria"]
    assert "origin" in kills


def test_exact_and_near_duplicates_are_measured():
    manifest = _small()
    manifest["documents"][1]["content_sha256"] = \
        manifest["documents"][0]["content_sha256"]
    manifest["documents"][2]["shingle_hashes"] = \
        manifest["documents"][0]["shingle_hashes"]
    report = validate_consented_manifest(manifest)
    assert report["metrics"]["exact_duplicates"] == 1
    assert report["metrics"]["near_duplicate_documents"] >= 2
    assert "near-duplicate-share" in report["kill_criteria"]


def test_concentration_and_sensitive_content_are_kills():
    manifest = _small()
    for doc in manifest["documents"]:
        doc["source"] = _SOURCES[0]["source"]
        doc["category"] = "notas"
    manifest["documents"][0]["sensitive"] = True
    kills = validate_consented_manifest(manifest)["kill_criteria"]
    assert "source-concentration" in kills
    assert "category-concentration" in kills
    assert "excluded-content-present" in kills


def test_short_documents_fail_quality():
    manifest = _small()
    for doc in manifest["documents"]:
        doc["token_count"] = 5
    kills = validate_consented_manifest(manifest)["kill_criteria"]
    assert "median-tokens" in kills
    assert "short-doc-share" in kills


def test_report_never_echoes_ids_or_refs():
    manifest = _small()
    manifest["revocations"] = [{
        "doc_id": manifest["documents"][0]["id"],
        "revoked_at": "2026-12-05", "reason_code": "withdrawn"}]
    blob = json.dumps(validate_consented_manifest(manifest))
    assert "synthetic-doc-0" not in blob
    assert "consent-registry-fixture-1" not in blob


def _evidence(**overrides):
    evidence = {
        "variant_type": "additive-rescue",
        "dev_queries": 300, "held_out_queries": 600,
        "variant_fired": 80, "baseline_failures": 100,
        "primary_delta": 0.03, "primary_delta_ci95_low": 0.005,
        "sign_test_p": 0.001, "regressions": 0,
        "baseline_passing": 500, "non_fired_identical_share": 1.0,
        "empty_rate_delta": 0.0, "p95_ms": 40.0,
        "baseline_p95_ms": 38.0,
        "subgroups": [{"queries": 200, "primary_delta": 0.01},
                      {"queries": 30, "primary_delta": -0.05}],
    }
    evidence.update(overrides)
    return evidence


def test_gate_met_only_for_eligible_real_corpus():
    synthetic_report = validate_consented_manifest(
        _synthetic_manifest())
    gate = consented_promotion_gate(synthetic_report, _evidence())
    assert gate["gate_met"] is False
    assert gate["criteria"]["corpus_promotion_eligible"] is False
    eligible = dict(synthetic_report, synthetic=False,
                    promotion_eligible=True)
    gate = consented_promotion_gate(eligible, _evidence())
    assert gate["gate_met"] is True
    assert gate["promotion_decision"] == "maintainer (not automatic)"


def test_gate_kill_criteria_each_block():
    eligible = {"promotion_eligible": True}
    for overrides in (
            {"held_out_queries": 599}, {"variant_fired": 79},
            {"baseline_failures": 99}, {"primary_delta": 0.019},
            {"primary_delta_ci95_low": 0.0}, {"sign_test_p": 0.01},
            {"regressions": 1},  # additive rescue: zero tolerance
            {"non_fired_identical_share": 0.999},
            {"empty_rate_delta": 0.001}, {"p95_ms": 80.0},
            {"subgroups": [{"queries": 50, "primary_delta": -0.021}]},
            {"dev_queries": None}):
        gate = consented_promotion_gate(eligible, _evidence(**overrides))
        assert gate["gate_met"] is False, overrides


def test_gate_rerank_regression_share_limit():
    eligible = {"promotion_eligible": True}
    ok = consented_promotion_gate(eligible, _evidence(
        variant_type="rerank", regressions=2, baseline_passing=500))
    assert ok["criteria"]["regressions_within_limit"] is True
    bad = consented_promotion_gate(eligible, _evidence(
        variant_type="rerank", regressions=3, baseline_passing=500))
    assert bad["criteria"]["regressions_within_limit"] is False


def test_cli_exit_codes(tmp_path, capsys):
    path = tmp_path / "synthetic-manifest.json"
    path.write_text(json.dumps(_synthetic_manifest()))
    assert main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["synthetic"] is True
    path.write_text(json.dumps(_small()))
    assert main([str(path)]) == 2
    assert main([str(tmp_path / "missing.json")]) == 2
