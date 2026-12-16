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
                    "qrels_independent": true},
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
and the grade-2 metrics in ``evaluate`` then read as zero -- the
loader does not remap judgments to flatter a ranking.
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
_CREDENTIAL_KEYS = {
    "api_key", "apikey", "password", "passwd", "token", "secret",
    "authorization", "cookie", "cookies", "credential", "credentials",
}
_TOP_KEYS = {"version", "kind", "provenance", "sha256",
             "entries", "queries"}
_PROVENANCE_KEYS = {"source", "source_url", "license", "retrieved",
                    "held_out", "qrels_independent"}
_ENTRY_KEYS = {"source", "id", "title", "body", "links"}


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
    if not isinstance(raw, dict) or set(raw) != _PROVENANCE_KEYS:
        raise ValueError("corpus provenance has unknown/missing fields")
    source = raw["source"]
    if not isinstance(source, str) or not 1 <= len(source.strip()) <= 200:
        raise ValueError("corpus provenance source must be named")
    url = raw["source_url"]
    parsed = urlparse(url) if isinstance(url, str) else None
    if parsed is None or parsed.scheme != "https" or not parsed.hostname \
            or parsed.username or parsed.password or len(url) > 500:
        raise ValueError(
            "corpus source_url must be a credential-free https URL")
    if raw["license"] not in _LICENSE_ALLOWLIST:
        raise ValueError(
            "corpus license is not in the allowlist; refusing "
            "(maintainer must verify/extend deliberately)")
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


def _check_queries(raw: Any, entry_ids: set[str]) -> list[dict]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= _MAX_QUERIES:
        raise ValueError("corpus queries must be a list of 1..5000")
    queries = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"query", "qrels"}:
            raise ValueError("corpus query has unknown/missing fields")
        query, qrels = item["query"], item["qrels"]
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
            raise ValueError("corpus query text must be 1..500 chars")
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
    for item in entries:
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
        # register() re-validates ids/title/body/links and refuses
        # duplicates/over-limit; the staged index is discarded on
        # any refusal, so loading stays atomic.
        index.register(item["source"], item["id"], title=item["title"],
                       body=item["body"], links=item["links"])
    queries = _check_queries(data["queries"], seen_ids)
    return index, queries, provenance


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
            metrics["idf"]["top1_grade2"] / n
            >= metrics["current"]["top1_grade2"] / n - 0.005,
    }
    return {"provenance": provenance, "documents": len(index),
            "queries": n, "metrics": metrics,
            "ndcg10_delta_idf_minus_current": round(delta, 4),
            "pre_registered_criteria_2_3": criteria,
            "criteria_2_3_met": all(criteria.values()),
            "promotion_decision": "maintainer (not automatic)"}
