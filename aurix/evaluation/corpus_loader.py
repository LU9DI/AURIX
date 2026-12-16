"""Fail-closed loader for a real held-out ranking corpus.

This is the missing piece named in docs/RANKING_IDF_DECISION.md:
when the maintainer supplies/authorizes a legitimate real corpus
(official source + verified licence + checksum), this loader turns
a local manifest file into the ``(ContentIndex, queries)`` pair
that ``aurix.evaluation.ranking.evaluate`` already measures, plus
the declared provenance. It downloads nothing and fabricates no
evidence: any doubt refuses the whole corpus (nothing partial is
returned), and loading a corpus never changes the default ranking
-- promotion stays the maintainer's explicit decision.

Manifest shape (JSON, exact keys everywhere, no extras)::

    {"version": 1, "kind": "aurix-real-corpus",
     "provenance": {"source": "<dataset name/id>",
                    "source_url": "https://<official source>",
                    "license": "<SPDX id from the allowlist>",
                    "retrieved": "YYYY-MM-DD",
                    "held_out": true,
                    "qrels_independent": true,
                    "consent_basis": "public-license"  # optional
                   },
     "sha256": "<digest of canonical entries+queries>",
     "entries": [{"source", "id", "title", "body", "links"}...],
     "queries": [{"query": "...", "qrels": {"<entry id>": 0..2}}...]}

Honesty limits: the checksum proves the entries/queries match the
manifest (integrity), not that the declared source/licence/
independence claims are true -- verifying those against the
official source is the maintainer's step before supplying the
file. ``held_out``/``qrels_independent`` must be declared ``true``
so synthetic or in-sample data cannot silently pose as held-out
real evidence. Entry ids must be unique across sources because
qrels (and ``evaluate``) key relevance by id alone. Grades are
loaded as declared (0..2); binary-relevance datasets keep grade 1
and ``evaluate`` then measures MRR/top1 at the grade-1 threshold
(``relevance_threshold``) instead of reading zero -- the loader
does not remap judgments to flatter a ranking.

Intake hardening (2026-12-16): provenance may declare a
``consent_basis`` -- ``public-license`` (default; SPDX allowlist
+ https source), ``maintainer-owned`` or ``explicit-consent``
(each pinned to its ``LicenseRef-*`` licence id, source may be
``local:maintainer-supplied`` instead of a URL). Any mismatched
combination refuses the corpus: a private corpus cannot pose as
publicly licensed, nor a public one hide behind consent. Entry
and query text is privacy-scanned (e-mail, formatted CPF,
credential-shaped strings); a hit refuses the whole corpus
without echoing the matched value -- redact before intake, the
loader never silently rewrites evidence. ``split_queries``
derives a deterministic dev/held-out split from the normalised
query text so the held-out side is reproducible and duplicate
queries cannot leak across sides. ``promotion_gate`` is the
pre-registered BM25-vs-current decision gate, including minimum
corpus size, so a handful of queries cannot "pass" promotion
criteria by noise. None of this promotes anything.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import re
from typing import Any
from urllib.parse import urlparse

from aurix.content_index import ContentIndex
from aurix.evaluation.ranking import evaluate

_MAX_FILE = 32_000_000
_MAX_QUERIES = 5000
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
# Licences under which a corpus may be redistributed/used for this
# evaluation without a separate legal decision. Anything else
# (unknown, proprietary, non-commercial/no-derivatives variants)
# fails closed until the maintainer extends this list deliberately.
_LICENSE_ALLOWLIST = {
    "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0",
    "CC-BY-SA-4.0", "CC0-1.0", "MIT", "ODbL-1.0",
}
# Consent bases for a corpus that is not a public dataset. Each is
# pinned to one licence id so the basis cannot be mixed with a
# public SPDX id (or vice versa) to blur provenance.
_CONSENT_LICENSES = {
    "maintainer-owned": "LicenseRef-Maintainer-Owned",
    "explicit-consent": "LicenseRef-Explicit-Consent",
}
_LOCAL_SOURCE = "local:maintainer-supplied"
_CREDENTIAL_KEYS = {
    "api_key", "apikey", "password", "passwd", "token", "secret",
    "authorization", "cookie", "cookies", "credential", "credentials",
}
_TOP_KEYS = {"version", "kind", "provenance", "sha256",
             "entries", "queries"}
_PROVENANCE_KEYS = {"source", "source_url", "license", "retrieved",
                    "held_out", "qrels_independent"}
_ENTRY_KEYS = {"source", "id", "title", "body", "links"}

# Privacy scan: shapes that must never ride into a ranking corpus.
# Deliberately narrow (formatted CPF, not any 11 digits; token
# prefixes with a long tail) so ordinary text is not refused, and
# the refusal names only the pattern kind and location -- never
# the matched value, which would copy the secret into logs.
_PRIVACY_PATTERNS = (
    ("email", re.compile(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("cpf", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
    ("credential", re.compile(
        r"(?:sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}"
        r"|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}"
        r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
        r"|Bearer\s+[A-Za-z0-9._-]{16,}"
        r"|https://[^/\s:@]+:[^/\s:@]+@)")),
)

# Pre-registered promotion gate minimums (docs/RANKING_IDF_DECISION
# criteria 1-3 plus size): below these, a delta is anecdote, not
# evidence, whatever its sign.
MIN_GATE_QUERIES = 50
MIN_GATE_DOCUMENTS = 200


def corpus_digest(entries: Any, queries: Any) -> str:
    """Canonical SHA-256 a manifest must declare for its payload.

    Corpus preparers compute the manifest ``sha256`` with this, so
    the digest covers exactly the entries and queries (including
    qrels) that will be measured -- tampering with either after
    the manifest is written is detected at load.
    """
    canonical = json.dumps({"entries": entries, "queries": queries},
                           ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _check_provenance(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not (
            set(raw) == _PROVENANCE_KEYS
            or set(raw) == _PROVENANCE_KEYS | {"consent_basis"}):
        raise ValueError("corpus provenance has unknown/missing fields")
    source = raw["source"]
    if not isinstance(source, str) or not 1 <= len(source.strip()) <= 200:
        raise ValueError("corpus provenance source must be named")
    basis = raw.get("consent_basis", "public-license")
    url = raw["source_url"]
    if basis == "public-license":
        if raw["license"] not in _LICENSE_ALLOWLIST:
            raise ValueError(
                "corpus license is not in the allowlist; refusing "
                "(maintainer must verify/extend deliberately)")
    elif basis in _CONSENT_LICENSES:
        if raw["license"] != _CONSENT_LICENSES[basis]:
            raise ValueError(
                "corpus consent_basis/license mismatch; refusing "
                "(private consent must declare its LicenseRef id)")
    else:
        raise ValueError("corpus consent_basis is not recognised")
    if url == _LOCAL_SOURCE and basis != "public-license":
        pass  # maintainer-supplied local corpus: no public URL
    else:
        parsed = urlparse(url) if isinstance(url, str) else None
        if parsed is None or parsed.scheme != "https" \
                or not parsed.hostname \
                or parsed.username or parsed.password or len(url) > 500:
            raise ValueError(
                "corpus source_url must be a credential-free https URL")
    try:
        retrieved = datetime.date.fromisoformat(raw["retrieved"])
    except (TypeError, ValueError) as exc:
        raise ValueError("corpus retrieved must be an ISO date") from exc
    if retrieved > datetime.date.today():
        raise ValueError("corpus retrieved date is in the future")
    if raw["held_out"] is not True:
        raise ValueError(
            "corpus must be declared held_out; in-sample data is "
            "not promotion evidence")
    if raw["qrels_independent"] is not True:
        raise ValueError(
            "corpus qrels must be declared independent of the "
            "ranking implementer")
    return dict(raw)


def _privacy_scan(text: Any, where: str) -> None:
    if not isinstance(text, str):
        return  # type validation elsewhere refuses non-text
    for kind, pattern in _PRIVACY_PATTERNS:
        if pattern.search(text):
            raise ValueError(
                f"corpus privacy scan refused: {kind} pattern in "
                f"{where}; redact before intake "
                "(matched value not echoed)")


def _check_queries(raw: Any, entry_ids: set[str]) -> list[dict]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= _MAX_QUERIES:
        raise ValueError("corpus queries must be a list of 1..5000")
    queries = []
    for pos, item in enumerate(raw):
        if not isinstance(item, dict) or set(item) != {"query", "qrels"}:
            raise ValueError("corpus query has unknown/missing fields")
        query, qrels = item["query"], item["qrels"]
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
            raise ValueError("corpus query text must be 1..500 chars")
        _privacy_scan(query, f"query {pos}")
        if not isinstance(qrels, dict) or not qrels:
            raise ValueError("corpus qrels must be a non-empty object")
        for doc_id, grade in qrels.items():
            if doc_id not in entry_ids:
                raise ValueError(
                    "corpus qrels reference an unknown entry id")
            if type(grade) is not int or not 0 <= grade <= 2:
                raise ValueError("corpus qrel grades must be ints 0..2")
        if not any(grade >= 1 for grade in qrels.values()):
            raise ValueError(
                "corpus query has no relevant document; it cannot "
                "measure ranking quality")
        queries.append({"query": query, "qrels": dict(qrels)})
    return queries


def load_real_corpus(path: Any) -> tuple[ContentIndex, list[dict],
                                         dict[str, Any]]:
    """Load a real-corpus manifest, or refuse it whole.

    Returns ``(index, queries, provenance)`` ready for
    ``ranking.evaluate``. Raises ``ValueError`` on any failed
    check; a refused corpus yields no partial index.
    """
    raw = pathlib.Path(path).read_bytes()
    if len(raw) > _MAX_FILE:
        raise ValueError("corpus file too large; nothing loaded")
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("corpus file is not valid JSON") from exc
    if not isinstance(data, dict) or set(data) != _TOP_KEYS \
            or data["version"] != 1 \
            or data["kind"] != "aurix-real-corpus":
        raise ValueError("invalid corpus manifest shape; nothing loaded")
    provenance = _check_provenance(data["provenance"])
    if not isinstance(data["sha256"], str) \
            or not _SHA256_RE.fullmatch(data["sha256"]):
        raise ValueError("corpus sha256 must be 64 lowercase hex chars")
    entries = data["entries"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("corpus entries must be a non-empty list")
    if corpus_digest(entries, data["queries"]) != data["sha256"]:
        raise ValueError(
            "corpus checksum mismatch; nothing loaded "
            "(entries/queries do not match the manifest)")
    index = ContentIndex()
    seen_ids: set[str] = set()
    for pos, item in enumerate(entries):
        if not isinstance(item, dict):
            raise ValueError("invalid corpus entry; nothing loaded")
        if set(item) & _CREDENTIAL_KEYS:
            raise ValueError("corpus entries never carry credentials")
        if set(item) != _ENTRY_KEYS:
            raise ValueError("corpus entry has unknown/missing fields")
        if item["id"] in seen_ids:
            raise ValueError(
                "corpus entry ids must be unique across sources "
                "(qrels key relevance by id alone)")
        seen_ids.add(item["id"])
        _privacy_scan(item["title"], f"entry {pos} title")
        _privacy_scan(item["body"], f"entry {pos} body")
        if isinstance(item["links"], list):
            for link in item["links"]:
                _privacy_scan(link, f"entry {pos} links")
        # register() re-validates ids/title/body/links and refuses
        # duplicates/over-limit; the staged index is discarded on
        # any refusal, so loading stays atomic.
        index.register(item["source"], item["id"], title=item["title"],
                       body=item["body"], links=item["links"])
    queries = _check_queries(data["queries"], seen_ids)
    return index, queries, provenance


def split_queries(queries: Any, *, held_out_fraction: float = 0.3,
                  salt: str = "aurix-corpus-v1") -> dict[str, Any]:
    """Deterministic dev/held-out split of labelled queries.

    Bucket = SHA-256(salt + normalised query text), so the split
    is reproducible from the manifest alone, independent of input
    order, and the same query text can never land on both sides.
    Duplicate normalised queries refuse the split (they would
    leak: tuning on the dev copy would tune on held-out). An
    empty side also refuses -- change fraction/salt deliberately
    and record it, never silently resample until it looks good.
    Only the held-out side is promotion evidence; dev exists for
    debugging the harness, not for adjusting the ranking.
    """
    if isinstance(held_out_fraction, bool) \
            or not isinstance(held_out_fraction, (int, float)) \
            or not 0.1 <= held_out_fraction <= 0.5:
        raise ValueError("held_out_fraction must be within 0.1..0.5")
    if not isinstance(salt, str) or not 1 <= len(salt) <= 64:
        raise ValueError("split salt must be 1..64 chars")
    if not isinstance(queries, list) \
            or not 2 <= len(queries) <= _MAX_QUERIES:
        raise ValueError("split needs a list of 2..5000 queries")
    dev: list[dict] = []
    held_out: list[dict] = []
    seen: set[str] = set()
    threshold = held_out_fraction * 1000
    for item in queries:
        if not isinstance(item, dict) \
                or not isinstance(item.get("query"), str) \
                or not item["query"].strip():
            raise ValueError("split queries need non-empty query text")
        normalised = " ".join(item["query"].lower().split())
        if normalised in seen:
            raise ValueError(
                "duplicate query text would leak across the split; "
                "deduplicate before intake")
        seen.add(normalised)
        bucket = int(hashlib.sha256(
            f"{salt}\0{normalised}".encode()).hexdigest(), 16) % 1000
        (held_out if bucket < threshold else dev).append(
            {"query": item["query"], "qrels": dict(item.get("qrels")
                                                   or {})})
    if not dev or not held_out:
        raise ValueError(
            "split produced an empty side; refusing "
            "(adjust fraction/salt deliberately and record it)")
    return {"dev": dev, "held_out": held_out,
            "held_out_fraction": held_out_fraction, "salt": salt}


def promotion_gate(metrics: Any, *, documents: int, queries: int,
                   candidate: str = "bm25") -> dict[str, Any]:
    """Pre-registered candidate-vs-current promotion gate.

    Registered before any real corpus exists (see
    docs/RANKING_IDF_DECISION.md): at least MIN_GATE_QUERIES
    held-out queries over at least MIN_GATE_DOCUMENTS documents,
    nDCG@10 gain >= 0.01 with more per-query wins than losses,
    MRR and top1 not worse than current - 0.005. ``gate_met`` is
    evidence for the maintainer's explicit decision, never an
    automatic promotion and never a default change.
    """
    if candidate not in ("bm25", "idf"):
        raise ValueError("gate candidate must be 'bm25' or 'idf'")
    if type(documents) is not int or documents < 1 \
            or type(queries) is not int or queries < 1:
        raise ValueError("gate needs positive document/query counts")
    try:
        cand, base = metrics[candidate], metrics["current"]
        wins_losses = metrics[f"{candidate}_vs_current_ndcg10"]
        delta = cand["ndcg10"] - base["ndcg10"]
        # Binary qrels: top1_grade2 is zero for every ranking, so
        # the no-regression criterion must read top1_relevant
        # (grade >= relevance_threshold) when evaluate reports it.
        # Legacy metric dicts without it keep the grade-2 field.
        top1_field = ("top1_relevant" if "top1_relevant" in cand
                      and "top1_relevant" in base else "top1_grade2")
        criteria = {
            "enough_held_out_queries": queries >= MIN_GATE_QUERIES,
            "enough_documents": documents >= MIN_GATE_DOCUMENTS,
            "ndcg10_gain_at_least_0.01": delta >= 0.01,
            "more_wins_than_losses":
                wins_losses["wins"] > wins_losses["losses"],
            "mrr_not_worse_than_0.005":
                cand["mrr"] >= base["mrr"] - 0.005,
            "top1_not_worse_than_0.005":
                cand[top1_field] / queries
                >= base[top1_field] / queries - 0.005,
        }
        c4 = metrics.get(f"{candidate}_vs_current_criterion4") \
            if isinstance(metrics, dict) else None
        criteria["same_result_set"] = isinstance(c4, dict) \
            and c4.get("same_result_set") is True
        criteria["latency_not_regressed"] = isinstance(c4, dict) \
            and c4.get("latency_not_regressed") is True
    except (KeyError, TypeError, ZeroDivisionError) as exc:
        raise ValueError("gate metrics are malformed") from exc
    return {"candidate": candidate, "documents": documents,
            "queries": queries, "top1_field": top1_field,
            "min_queries": MIN_GATE_QUERIES,
            "min_documents": MIN_GATE_DOCUMENTS,
            "ndcg10_delta_candidate_minus_current": round(delta, 4),
            "criteria": criteria,
            "gate_met": all(criteria.values()),
            "promotion_decision": "maintainer (not automatic)"}


def evaluate_real_corpus(path: Any) -> dict[str, Any]:
    """Measure both rankings on a verified real corpus.

    Reports the pre-registered promotion criteria 2-3 from
    docs/RANKING_IDF_DECISION.md (material nDCG gain with more
    wins than losses; MRR/top1 not materially worse). Meeting
    them is evidence for the maintainer, never an automatic
    promotion: criterion 5 (explicit maintainer decision) and
    the default ordering are untouched by this function.
    """
    index, queries, provenance = load_real_corpus(path)
    metrics = evaluate(index, queries)
    n = len(queries)
    delta = metrics["idf"]["ndcg10"] - metrics["current"]["ndcg10"]
    wins_losses = metrics["idf_vs_current_ndcg10"]
    criteria = {
        "ndcg10_gain_at_least_0.01": delta >= 0.01,
        "more_wins_than_losses":
            wins_losses["wins"] > wins_losses["losses"],
        "mrr_not_worse_than_0.005":
            metrics["idf"]["mrr"] >= metrics["current"]["mrr"] - 0.005,
        "top1_not_worse_than_0.005":
            metrics["idf"]["top1_relevant"] / n
            >= metrics["current"]["top1_relevant"] / n - 0.005,
    }
    return {"provenance": provenance, "documents": len(index),
            "queries": n, "metrics": metrics,
            "ndcg10_delta_idf_minus_current": round(delta, 4),
            "pre_registered_criteria_2_3": criteria,
            "criteria_2_3_met": all(criteria.values()),
            "bm25_promotion_gate": promotion_gate(
                metrics, documents=len(index), queries=n,
                candidate="bm25"),
            "promotion_decision": "maintainer (not automatic)"}
