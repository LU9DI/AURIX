"""evidence_manifest/v1: the sole gatekeeper for corpus/promotion.

A feature that depends on a real consented corpus stays held
(default untouched) until an ``evidence_manifest/v1`` manifest
passes this validator. There is no parallel path: the manifest
embeds the corpus manifest built by ``consented_intake`` and the
aggregate promotion evidence, and this module recomputes
``validate_consented_manifest`` + ``consented_promotion_gate``
itself -- a declared report is never trusted. Evidence is bound to
the corpus by ``corpus_id`` + SHA-256 of the canonical corpus
manifest JSON, so swapping the corpus after measuring blocks.

Three verdicts only (pre-registered 2026-12-18 in
docs/CONSENTED_CORPUS_VALIDATOR.md, before any real corpus):
``blocked`` (shape/schema invalid, corpus refused or synthetic,
evidence missing/malformed, binding broken, or any section-7 gate
criterion unmet -- the feature stays held, which is today's state:
no real corpus exists), ``pass_with_restrictions`` (eligible +
gate met, but a restriction derived from the numbers applies),
and ``pass``. Passing is a recommendation for an explicit
maintainer decision (spec section 8), never a promotion or an
automatic feature activation. Fail-closed throughout: unknown or
missing keys, wrong types, out-of-range or non-finite numbers all
block. The report is aggregate-only (no ids, refs, or content).

CLI: ``python -m aurix.evaluation.evidence_manifest MANIFEST.json``
exit 0 = pass, 3 = pass with restrictions, 2 = blocked.
"""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import re
import sys
from typing import Any

from aurix.evaluation.consented_corpus import (
    consented_promotion_gate,
    validate_consented_manifest,
)
from aurix.evaluation.consented_intake import build_manifest

SCHEMA = "evidence_manifest/v1"
_TOP_KEYS = {"schema", "feature", "corpus_manifest",
             "promotion_evidence"}
_FEATURE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_VARIANT_TYPES = {"additive-rescue", "rerank"}
_EVIDENCE_KEYS = {
    "variant_type", "corpus_id", "corpus_manifest_sha256",
    "dev_queries", "held_out_queries", "variant_fired",
    "baseline_failures", "primary_delta", "primary_delta_ci95_low",
    "sign_test_p", "regressions", "baseline_passing",
    "non_fired_identical_share", "empty_rate_delta", "p95_ms",
    "baseline_p95_ms", "subgroups",
}
_COUNT_KEYS = ("dev_queries", "held_out_queries", "variant_fired",
               "baseline_failures", "regressions", "baseline_passing")
# Restriction thresholds (pre-registered; derived, never declared).
RESTRICTION_MAX_SOURCE_SHARE = 0.50
RESTRICTION_MIN_MEDIAN_TOKENS = 100
RESTRICTION_MIN_SUBGROUP_QUERIES = 50
RESTRICTION_MAX_P95_RATIO = 1.10


class EvidenceManifestError(ValueError):
    """Refusal with a stable code; never carries content or paths."""


def corpus_manifest_sha256(corpus_manifest: Any) -> str | None:
    """SHA-256 of the canonical corpus-manifest JSON, or None."""
    try:
        canonical = json.dumps(corpus_manifest, sort_keys=True,
                               separators=(",", ":"),
                               ensure_ascii=False)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_evidence_manifest(feature: Any, declaration: Any,
                            root: str | pathlib.Path,
                            promotion_evidence: Any = None) -> dict:
    """Intake -> evidence manifest, binding evidence to the corpus.

    Builds the corpus manifest with the existing local intake
    (``IntakeError`` propagates, code only) and stamps/verifies the
    corpus binding on the evidence. Without evidence the manifest
    is still buildable -- and validates as ``blocked``, which is
    the honest state until a real corpus and measurement exist.
    """
    if not isinstance(feature, str) \
            or not _FEATURE_RE.fullmatch(feature):
        raise EvidenceManifestError("feature")
    corpus_manifest = build_manifest(declaration, root)
    evidence = None
    if promotion_evidence is not None:
        if not isinstance(promotion_evidence, dict):
            raise EvidenceManifestError("promotion-evidence-shape")
        evidence = dict(promotion_evidence)
        binding = {"corpus_id": corpus_manifest["corpus_id"],
                   "corpus_manifest_sha256":
                       corpus_manifest_sha256(corpus_manifest)}
        for key, expected in binding.items():
            if key in evidence and evidence[key] != expected:
                raise EvidenceManifestError("corpus-binding")
            evidence[key] = expected
    return {"schema": SCHEMA, "feature": feature,
            "corpus_manifest": corpus_manifest,
            "promotion_evidence": evidence}


def _finite(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _evidence_blockers(evidence: Any, corpus_manifest: Any) -> list:
    """Shape/range/binding blockers for the promotion evidence."""
    if evidence is None:
        return ["promotion-evidence-missing"]
    if not isinstance(evidence, dict) \
            or set(evidence) != _EVIDENCE_KEYS:
        return ["promotion-evidence-shape"]
    blockers: list[str] = []

    def block(code: str) -> None:
        if code not in blockers:
            blockers.append(code)

    if evidence["variant_type"] not in _VARIANT_TYPES:
        block("evidence-variant-type")
    for key in _COUNT_KEYS:
        if type(evidence[key]) is not int or evidence[key] < 0:
            block(f"evidence-{key}")
    for key, low, high in (
            ("primary_delta", -1.0, 1.0),
            ("primary_delta_ci95_low", -1.0, 1.0),
            ("sign_test_p", 0.0, 1.0),
            ("non_fired_identical_share", 0.0, 1.0),
            ("empty_rate_delta", -1.0, 1.0)):
        if not _finite(evidence[key]) \
                or not low <= evidence[key] <= high:
            block(f"evidence-{key}")
    for key in ("p95_ms", "baseline_p95_ms"):
        if not _finite(evidence[key]) or evidence[key] <= 0:
            block(f"evidence-{key}")
    subgroups = evidence["subgroups"]
    if not isinstance(subgroups, list) or any(
            not isinstance(s, dict)
            or set(s) != {"queries", "primary_delta"}
            or type(s["queries"]) is not int or s["queries"] < 0
            or not _finite(s["primary_delta"])
            or not -1.0 <= s["primary_delta"] <= 1.0
            for s in subgroups):
        block("evidence-subgroups")
    corpus_id = corpus_manifest.get("corpus_id") \
        if isinstance(corpus_manifest, dict) else None
    digest = corpus_manifest_sha256(corpus_manifest)
    if evidence["corpus_id"] != corpus_id or digest is None \
            or not isinstance(evidence["corpus_manifest_sha256"], str) \
            or not _SHA256_RE.fullmatch(
                evidence["corpus_manifest_sha256"]) \
            or evidence["corpus_manifest_sha256"] != digest:
        block("corpus-binding")
    return blockers


def _restrictions(report: dict, evidence: dict) -> list:
    metrics = report["metrics"]
    found = []
    if metrics.get("revocations_applied", 0) > 0:
        found.append("revocations-applied")
    if metrics.get("near_duplicate_documents", 0) > 0:
        found.append("near-duplicates-present")
    if metrics.get("languages") == 1:
        found.append("single-language")
    if (metrics.get("max_source_share") or 0) \
            > RESTRICTION_MAX_SOURCE_SHARE:
        found.append("source-share-above-half")
    if metrics.get("median_tokens", 0) < RESTRICTION_MIN_MEDIAN_TOKENS:
        found.append("median-tokens-below-100")
    if any(s["queries"] < RESTRICTION_MIN_SUBGROUP_QUERIES
           for s in evidence["subgroups"]):
        found.append("subgroup-unmeasured")
    if evidence["regressions"] > 0:
        found.append("regressions-present")
    if evidence["p95_ms"] > evidence["baseline_p95_ms"] \
            * RESTRICTION_MAX_P95_RATIO:
        found.append("p95-above-baseline-plus-10pct")
    return found


def validate_evidence_manifest(manifest: Any) -> dict:
    """Validate an evidence_manifest/v1 dict; never raises.

    Recomputes the corpus report and promotion gate from the
    embedded manifest/evidence. Any doubt blocks (fail-closed).
    """
    result: dict[str, Any] = {
        "schema": SCHEMA, "verdict": "blocked", "feature": None,
        "feature_release": "hold", "blockers": [],
        "restrictions": [], "corpus": None, "gate": None,
        "promotion_decision": "maintainer (not automatic)",
    }
    if not isinstance(manifest, dict) \
            or set(manifest) != _TOP_KEYS:
        result["blockers"] = ["shape"]
        return result
    blockers: list[str] = []
    if manifest["schema"] != SCHEMA:
        blockers.append("schema")
    feature = manifest["feature"]
    if isinstance(feature, str) and _FEATURE_RE.fullmatch(feature):
        result["feature"] = feature
    else:
        blockers.append("feature")
    corpus_manifest = manifest["corpus_manifest"]
    if not isinstance(corpus_manifest, dict):
        blockers.append("corpus-manifest-missing")
        result["blockers"] = blockers
        return result
    report = validate_consented_manifest(corpus_manifest)
    result["corpus"] = report
    if report["verdict"] != "pass":
        blockers.append("corpus-refused")
    elif report.get("synthetic"):
        blockers.append("corpus-synthetic")
    elif report.get("corpus_role") != "real-use":
        # Public-shadow / undeclared role: shadow measurement only,
        # never promotion evidence (spec section 1, no qrels/real use).
        blockers.append("corpus-not-real-use")
    evidence = manifest["promotion_evidence"]
    blockers.extend(_evidence_blockers(evidence, corpus_manifest))
    if blockers:
        result["blockers"] = blockers
        return result
    gate = consented_promotion_gate(report, evidence)
    result["gate"] = gate
    if not gate["gate_met"]:
        result["blockers"] = ["gate-not-met"]
        return result
    restrictions = _restrictions(report, evidence)
    result["restrictions"] = restrictions
    result["verdict"] = ("pass_with_restrictions" if restrictions
                         else "pass")
    result["feature_release"] = "eligible-for-maintainer-decision"
    return result


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(json.dumps({"schema": SCHEMA, "verdict": "blocked",
                          "blockers": ["usage"]}))
        return 2
    try:
        manifest = json.loads(
            pathlib.Path(args[0]).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        print(json.dumps({"schema": SCHEMA, "verdict": "blocked",
                          "blockers": ["unreadable-manifest"]}))
        return 2
    result = validate_evidence_manifest(manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"pass": 0, "pass_with_restrictions": 3}.get(
        result["verdict"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
