"""Executable validator for a consented real corpus manifest.

Implements sections 2-4 and 7 of docs/REAL_CORPUS_PROMOTION_SPEC.md
as code, registered before any real corpus exists (2026-12-18).
The manifest carries metadata and hashes only -- no raw document
text, no queries, no qrels -- so an aggregate report can be
committed while the corpus itself stays local (spec section 3).
Near-duplicate detection runs on per-document shingle hashes
(64-bit ints of normalised token 5-grams, computed at intake),
never on content this module sees.

Honesty limits: this validates the *declared* manifest (consent
basis per source, origin, revocations applied, quality/diversity/
dedup arithmetic). It cannot prove consent was really given or
that hashes match real documents; that verification is the
maintainer's intake step. A manifest declared ``synthetic: true``
can pass every structural check and still never be promotion
evidence -- ``promotion_eligible`` stays False. Same for a
``corpus_role`` other than ``real-use`` (public-shadow corpora and
undeclared roles, fail-closed): structural pass is not promotion
evidence without the maintainer's real use + judged queries/qrels
(spec section 1). Passing the gate
produces a recommendation, never a promotion (spec section 8).

CLI: ``python -m aurix.evaluation.consented_corpus MANIFEST.json``
prints the aggregate report as JSON; exit 0 = pass, 2 = refused.
"""

from __future__ import annotations

import collections
import datetime
import hashlib
import json
import math
import pathlib
import re
import sys
from typing import Any
from urllib.parse import urlparse

# --- Pre-registered thresholds (spec sections 2 and 4) -----------
# Changing any of these after collection starts requires amending
# docs/CONSENTED_CORPUS_VALIDATOR.md before measuring, never after
# seeing a result.
MIN_DOCUMENTS = 5000          # distinct, after dedup + revocation
MIN_SOURCES = 3
MIN_CATEGORIES = 4
MAX_SOURCE_SHARE = 0.70       # spec section 2
MAX_CATEGORY_SHARE = 0.60
MIN_SOURCE_EFFECTIVE_DIVERSITY = 2.0    # exp(Shannon entropy)
MIN_CATEGORY_EFFECTIVE_DIVERSITY = 2.5
MIN_MEDIAN_TOKENS = 50
MIN_P10_TOKENS = 20
MAX_SHORT_DOC_SHARE = 0.02    # documents under MIN_P10_TOKENS
MAX_EXACT_DUP_SHARE = 0.01    # duplicate content hashes / declared
MAX_NEAR_DUP_SHARE = 0.02     # docs in a near-dup pair / declared
NEAR_DUP_JACCARD = 0.8        # spec section 5 cluster threshold
MIN_SHINGLE_COVERAGE = 0.95   # docs carrying shingle hashes
MAX_REVOCATION_SHARE = 0.10   # revoked / (declared + revoked)
MAX_RETENTION_DAYS = 365

CONSENT_BASES = {"owner", "explicit-consent", "public-license",
                 "contract"}
REQUIRED_EXCLUSIONS = {"sensitive", "minors", "secrets",
                       "third-party-no-consent"}
PURPOSE = "retrieval promotion measurement only"
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
CORPUS_ROLES = {"real-use", "public-shadow"}
_TOP_KEYS = {"version", "kind", "corpus_id", "synthetic", "purpose",
             "controller", "rights_channel",
             "retention_days_after_decision", "created_at",
             "sources", "exclusions", "revocations", "documents"}
_TOP_OPTIONAL = {"corpus_role"}
_SOURCE_KEYS = {"source", "consent_basis", "license_or_consent_ref",
                "collected_at", "origin"}
_DOC_KEYS = {"id", "source", "language", "category", "collected_at",
             "content_sha256", "token_count", "shingle_hashes"}
_DOC_OPTIONAL = {"consent_basis", "sensitive", "minor"}


def shingle_hashes(text: str, *, width: int = 5) -> list[int]:
    """Intake helper: 64-bit hashes of normalised token 5-grams.

    Lets intake publish near-duplicate evidence without publishing
    text. Short documents hash as one whole-document shingle.
    """
    tokens = re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE)
    if not tokens:
        return []
    grams = ([" ".join(tokens)] if len(tokens) < width else
             [" ".join(tokens[i:i + width])
              for i in range(len(tokens) - width + 1)])
    return sorted({int.from_bytes(
        hashlib.sha256(g.encode()).digest()[:8], "big")
        for g in grams})


def _date(value: Any) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _effective_diversity(counts: collections.Counter) -> float:
    total = sum(counts.values())
    if not total:
        return 0.0
    return math.exp(-sum((c / total) * math.log(c / total)
                         for c in counts.values() if c))


def _near_dup_docs(docs: list[dict]) -> set[int]:
    """Indexes of docs in some pair with shingle Jaccard >= 0.8.

    Candidate pairs come from an inverted index over shingles;
    a shingle shared by >2% of docs is boilerplate and skipped,
    which bounds pair work on a 5,000+ doc manifest.
    """
    sets = [set(d["shingle_hashes"]) if isinstance(
        d.get("shingle_hashes"), list) else set() for d in docs]
    index: dict[int, list[int]] = collections.defaultdict(list)
    for i, shingles in enumerate(sets):
        for shingle in shingles:
            index[shingle].append(i)
    boilerplate = max(10, len(docs) // 50)
    shared: collections.Counter = collections.Counter()
    for members in index.values():
        if len(members) > boilerplate:
            continue
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                shared[(members[a], members[b])] += 1
    flagged: set[int] = set()
    for (a, b), common in shared.items():
        union = len(sets[a]) + len(sets[b]) - common
        if union and common / union >= NEAR_DUP_JACCARD:
            flagged.update((a, b))
    return flagged


def validate_consented_manifest(manifest: Any) -> dict[str, Any]:
    """Validate a manifest dict; return the aggregate report.

    Never raises on bad input and never echoes document ids,
    refs, or content: failures are named kill criteria with
    counts, so the report is safe to commit (spec section 3).
    ``verdict`` is ``pass`` only with zero kill criteria;
    ``promotion_eligible`` additionally requires a non-synthetic
    corpus. Kill criteria are listed in
    docs/CONSENTED_CORPUS_VALIDATOR.md.
    """
    kills: list[str] = []
    metrics: dict[str, Any] = {}

    def kill(code: str) -> None:
        if code not in kills:
            kills.append(code)

    if not isinstance(manifest, dict) \
            or not _TOP_KEYS <= set(manifest) \
            or set(manifest) - _TOP_KEYS - _TOP_OPTIONAL \
            or manifest.get("version") != 1 \
            or manifest.get("kind") != "aurix-consented-corpus":
        return {"verdict": "refused", "kill_criteria": ["shape"],
                "promotion_eligible": False, "metrics": {}}
    corpus_role = manifest.get("corpus_role", "undeclared")
    if corpus_role not in CORPUS_ROLES | {"undeclared"}:
        kill("corpus-role")
        corpus_role = "undeclared"  # fail closed: never real-use
    synthetic = manifest["synthetic"]
    if not isinstance(synthetic, bool):
        kill("synthetic-undeclared")
        synthetic = True  # fail closed: treat as not real
    if manifest["purpose"] != PURPOSE:
        kill("purpose")
    for field in ("corpus_id", "controller", "rights_channel"):
        if not isinstance(manifest[field], str) \
                or not manifest[field].strip():
            kill(f"missing-{field}")
    retention = manifest["retention_days_after_decision"]
    if type(retention) is not int \
            or not 1 <= retention <= MAX_RETENTION_DAYS:
        kill("retention")
    created = _date(manifest["created_at"])
    if created is None or created > datetime.date.today():
        kill("created-at")
    exclusions = manifest["exclusions"]
    if not isinstance(exclusions, list) \
            or not REQUIRED_EXCLUSIONS <= set(exclusions):
        kill("exclusions")

    sources: dict[str, dict] = {}
    raw_sources = manifest["sources"]
    if not isinstance(raw_sources, list) or not raw_sources:
        kill("sources")
        raw_sources = []
    for src in raw_sources:
        if not isinstance(src, dict) or set(src) != _SOURCE_KEYS:
            kill("source-shape")
            continue
        name = src["source"]
        if not isinstance(name, str) or not name.strip() \
                or name in sources:
            kill("source-name")
            continue
        sources[name] = src
        if src["consent_basis"] not in CONSENT_BASES:
            kill("consent-basis")
        ref = src["license_or_consent_ref"]
        if src["consent_basis"] != "owner" and (
                not isinstance(ref, str) or not ref.strip()):
            kill("consent-ref")
        collected = _date(src["collected_at"])
        if collected is None or (created and collected > created):
            kill("source-collected-at")
        origin = src["origin"]
        if origin == "local:maintainer-supplied":
            if src["consent_basis"] == "public-license":
                kill("origin")  # public licence needs a public origin
        elif isinstance(origin, str):
            parsed = urlparse(origin)
            if parsed.scheme != "https" or not parsed.hostname \
                    or parsed.username or parsed.password:
                kill("origin")
        else:
            kill("origin")
    metrics["sources_declared"] = len(sources)

    revoked_ids: list[Any] = []
    raw_revocations = manifest["revocations"]
    if not isinstance(raw_revocations, list):
        kill("revocations")
        raw_revocations = []
    for rev in raw_revocations:
        if not isinstance(rev, dict) or set(rev) != {
                "doc_id", "revoked_at", "reason_code"} \
                or _date(rev.get("revoked_at")) is None \
                or not isinstance(rev.get("reason_code"), str) \
                or not rev["reason_code"].strip():
            kill("revocation-shape")
            continue
        revoked_ids.append(rev["doc_id"])
    if len(revoked_ids) != len(set(map(str, revoked_ids))):
        kill("revocation-duplicate")
    revoked = set(map(str, revoked_ids))

    docs = manifest["documents"]
    if not isinstance(docs, list):
        kill("documents")
        docs = []
    seen_ids: set[str] = set()
    hashes: collections.Counter = collections.Counter()
    by_source: collections.Counter = collections.Counter()
    by_category: collections.Counter = collections.Counter()
    by_language: collections.Counter = collections.Counter()
    token_counts: list[int] = []
    shingle_docs = 0
    valid_docs: list[dict] = []
    for doc in docs:
        if not isinstance(doc, dict) \
                or not _DOC_KEYS <= set(doc) \
                or set(doc) - _DOC_KEYS - _DOC_OPTIONAL:
            kill("document-shape")
            continue
        doc_id = doc["id"]
        if not isinstance(doc_id, str) or not doc_id.strip() \
                or doc_id in seen_ids:
            kill("document-id")
            continue
        seen_ids.add(doc_id)
        if doc_id in revoked:
            kill("revoked-still-present")
        if doc.get("sensitive") is True or doc.get("minor") is True:
            kill("excluded-content-present")
        source = sources.get(doc["source"])
        if source is None:
            kill("document-source-undeclared")
        else:
            basis = doc.get("consent_basis", source["consent_basis"])
            if basis not in CONSENT_BASES \
                    or basis != source["consent_basis"]:
                kill("document-consent-mismatch")
            by_source[doc["source"]] += 1
        for field, counter in (("category", by_category),
                               ("language", by_language)):
            value = doc[field]
            if isinstance(value, str) and value.strip():
                counter[value] += 1
            else:
                kill(f"document-{field}")
        collected = _date(doc["collected_at"])
        if collected is None or (created and collected > created):
            kill("document-collected-at")
        if not isinstance(doc["content_sha256"], str) \
                or not _SHA256_RE.fullmatch(doc["content_sha256"]):
            kill("document-hash")
        else:
            hashes[doc["content_sha256"]] += 1
        tokens = doc["token_count"]
        if type(tokens) is not int or tokens <= 0:
            kill("document-empty")
        else:
            token_counts.append(tokens)
        shingles = doc["shingle_hashes"]
        if isinstance(shingles, list) and shingles and all(
                type(s) is int and 0 <= s < 2**64 for s in shingles):
            shingle_docs += 1
        valid_docs.append(doc)

    declared = len(docs)
    distinct = len(hashes)
    exact_dups = declared - distinct
    near_dup = _near_dup_docs(valid_docs) if valid_docs else set()
    metrics.update({
        "documents_declared": declared,
        "documents_distinct_after_dedup": distinct,
        "exact_duplicates": exact_dups,
        "near_duplicate_documents": len(near_dup),
        "revocations_applied": len(revoked),
        "sources_used": len(by_source),
        "categories": len(by_category),
        "languages": len(by_language),
        "max_source_share": round(
            max(by_source.values(), default=0) / declared, 4)
        if declared else None,
        "max_category_share": round(
            max(by_category.values(), default=0) / declared, 4)
        if declared else None,
        "source_effective_diversity": round(
            _effective_diversity(by_source), 3),
        "category_effective_diversity": round(
            _effective_diversity(by_category), 3),
        "shingle_coverage": round(shingle_docs / declared, 4)
        if declared else None,
    })
    if token_counts:
        ordered = sorted(token_counts)
        metrics["median_tokens"] = ordered[len(ordered) // 2]
        metrics["p10_tokens"] = ordered[
            max(0, int(0.10 * len(ordered)) - 1)]
        metrics["short_doc_share"] = round(
            sum(1 for t in ordered if t < MIN_P10_TOKENS)
            / len(ordered), 4)
    if distinct < MIN_DOCUMENTS:
        kill("below-min-documents")
    if declared and exact_dups / declared > MAX_EXACT_DUP_SHARE:
        kill("exact-duplicate-share")
    if declared and len(near_dup) / declared > MAX_NEAR_DUP_SHARE:
        kill("near-duplicate-share")
    if declared and shingle_docs / declared < MIN_SHINGLE_COVERAGE:
        kill("shingle-coverage")
    if len(by_source) < MIN_SOURCES:
        kill("source-diversity")
    if len(by_category) < MIN_CATEGORIES:
        kill("category-diversity")
    if metrics["max_source_share"] is not None and \
            metrics["max_source_share"] > MAX_SOURCE_SHARE:
        kill("source-concentration")
    if metrics["max_category_share"] is not None and \
            metrics["max_category_share"] > MAX_CATEGORY_SHARE:
        kill("category-concentration")
    if metrics["source_effective_diversity"] \
            < MIN_SOURCE_EFFECTIVE_DIVERSITY:
        kill("source-effective-diversity")
    if metrics["category_effective_diversity"] \
            < MIN_CATEGORY_EFFECTIVE_DIVERSITY:
        kill("category-effective-diversity")
    if metrics.get("median_tokens", 0) < MIN_MEDIAN_TOKENS:
        kill("median-tokens")
    if metrics.get("p10_tokens", 0) < MIN_P10_TOKENS:
        kill("p10-tokens")
    if metrics.get("short_doc_share", 1) > MAX_SHORT_DOC_SHARE:
        kill("short-doc-share")
    total_ever = declared + len(revoked)
    if total_ever and len(revoked) / total_ever \
            > MAX_REVOCATION_SHARE:
        kill("revocation-share")

    verdict = "pass" if not kills else "refused"
    return {"verdict": verdict, "kill_criteria": kills,
            "synthetic": synthetic, "corpus_role": corpus_role,
            "promotion_eligible": verdict == "pass" and not synthetic
            and corpus_role == "real-use",
            "min_documents": MIN_DOCUMENTS, "metrics": metrics}


# --- Pre-registered promotion gate, new slice (spec section 7) ---
# Registered 2026-12-18, before any real corpus or measurement.
# One variant per registration; passing is a recommendation only.
GATE_MIN_DEV_QUERIES = 300
GATE_MIN_HELD_OUT_QUERIES = 600
GATE_MIN_FIRED = 80
GATE_MIN_BASELINE_FAILURES = 100
GATE_MIN_PRIMARY_DELTA = 0.02
GATE_MAX_SIGN_P = 0.01
GATE_MAX_REGRESSION_SHARE = 0.005   # of baseline-passing queries
GATE_MAX_P95_MS = 80.0
GATE_MAX_P95_RATIO = 1.20
GATE_MIN_SUBGROUP_QUERIES = 50
GATE_MIN_SUBGROUP_DELTA = -0.02


def consented_promotion_gate(report: Any, evidence: Any) -> dict:
    """Section-7 gate over a validator report + measured evidence.

    ``evidence`` is the aggregate measurement dict (counts, paired
    delta with bootstrap CI, sign-test p, regressions, latency,
    subgroups) -- never per-query real data. Malformed or missing
    evidence fails closed criterion by criterion.
    """
    ev = evidence if isinstance(evidence, dict) else {}

    def num(key: str) -> float | None:
        value = ev.get(key)
        return float(value) if type(value) in (int, float) else None

    dev, held = num("dev_queries"), num("held_out_queries")
    fired, failures = num("variant_fired"), num("baseline_failures")
    delta, ci_low = num("primary_delta"), num("primary_delta_ci95_low")
    sign_p = num("sign_test_p")
    regressions = num("regressions")
    passing = num("baseline_passing")
    identical = num("non_fired_identical_share")
    empty_delta = num("empty_rate_delta")
    p95, base_p95 = num("p95_ms"), num("baseline_p95_ms")
    subgroups = ev.get("subgroups")
    subgroup_ok = isinstance(subgroups, list) and all(
        isinstance(s, dict)
        and type(s.get("queries")) is int
        and type(s.get("primary_delta")) in (int, float)
        and (s["queries"] < GATE_MIN_SUBGROUP_QUERIES
             or s["primary_delta"] >= GATE_MIN_SUBGROUP_DELTA)
        for s in subgroups)
    additive = ev.get("variant_type") == "additive-rescue"
    criteria = {
        "corpus_promotion_eligible": isinstance(report, dict)
        and report.get("promotion_eligible") is True,
        "dev_queries_at_least_300": dev is not None
        and dev >= GATE_MIN_DEV_QUERIES,
        "held_out_queries_at_least_600": held is not None
        and held >= GATE_MIN_HELD_OUT_QUERIES,
        "variant_fired_at_least_80": fired is not None
        and fired >= GATE_MIN_FIRED,
        "baseline_failures_at_least_100": failures is not None
        and failures >= GATE_MIN_BASELINE_FAILURES,
        "primary_delta_at_least_0.02": delta is not None
        and delta >= GATE_MIN_PRIMARY_DELTA,
        "ci95_low_above_zero": ci_low is not None and ci_low > 0,
        "sign_test_p_below_0.01": sign_p is not None
        and sign_p < GATE_MAX_SIGN_P,
        "regressions_within_limit": regressions is not None
        and passing is not None and passing > 0
        and (regressions == 0 if additive
             else regressions / passing <= GATE_MAX_REGRESSION_SHARE),
        "non_fired_identical_100pct": identical == 1.0,
        "empty_rate_not_increased": empty_delta is not None
        and empty_delta <= 0,
        "p95_within_limit": p95 is not None and base_p95 is not None
        and base_p95 > 0 and p95 < GATE_MAX_P95_MS
        and p95 <= base_p95 * GATE_MAX_P95_RATIO,
        "subgroups_within_floor": subgroup_ok,
    }
    return {"criteria": criteria,
            "gate_met": all(criteria.values()),
            "variant_type": ev.get("variant_type"),
            "promotion_decision": "maintainer (not automatic)"}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m aurix.evaluation.consented_corpus "
              "MANIFEST.json", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(
            pathlib.Path(args[0]).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        print(json.dumps({"verdict": "refused",
                          "kill_criteria": ["unreadable-manifest"],
                          "promotion_eligible": False}))
        return 2
    report = validate_consented_manifest(manifest)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["verdict"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
