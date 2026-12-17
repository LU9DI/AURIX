"""Opt-in proximity (minimum-window) rerank over the baseline pool.

Gap: postings store weighted term frequency only, so positions are
invisible to ``ContentIndex.search``.  Exact-phrase rerank (#165)
promotes only adjacent terms in query order; a document with the
terms close but not a phrase (reordered, intervening word) still
loses to one repeating the terms scattered through the whole body.
Temporal dedupe (#162), multi-hop (#163), typo (#164), exclude
(#166), thin-AND supplement (#167) and MMR diversity (#169) do not
address positional proximity.

Design (opt-in only; ``ContentIndex.search`` and every default are
byte-identical -- this module runs only when a caller asks):

1. Candidate pool = baseline ``search`` (relaxed, chosen ranking)
   with ``limit=pool``; no new candidates are invented.
2. For each hit, the minimum token window (span) covering every
   distinct query term, computed separately for title and body
   (accent/case-folded exactly as the index tokenizes); the smaller
   span wins.  A field missing any term has no span.
3. Hits with ``span <= window`` come first (span ascending, baseline
   order inside), the rest keep baseline order.  Single-term
   queries and pools with no proximity match return the baseline
   order unchanged, annotated ``baseline_rank``,
   ``proximity_span``, ``proximity_match`` and ``proximity_field``.

Bounded work: pool at most 100, at most 20 distinct query terms,
window 2..50.  Evidence and the pre-registered gate live in
docs/PROXIMITY_RERANK.md; promotion needs a real consenting corpus
and Lucas's decision, exactly like bm25.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _validate(query: Any, limit: int, pool: int, window: int,
              ranking: str) -> list[str]:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if type(pool) is not int or not 1 <= pool <= 100:
        raise ValueError("pool must be an int in 1..100")
    if type(window) is not int or not 2 <= window <= 50:
        raise ValueError("window must be an int in 2..50")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > 20:
        raise ValueError("query must have at most 20 unique terms")
    return terms


def _min_span(tokens: list[str], terms: list[str]) -> int | None:
    """Smallest window covering every term once, or None."""
    wanted = set(terms)
    occurrences = [(pos, tok) for pos, tok in enumerate(tokens)
                   if tok in wanted]
    counts: dict[str, int] = {}
    covered = 0
    best: int | None = None
    left = 0
    for pos, tok in occurrences:
        if counts.get(tok, 0) == 0:
            covered += 1
        counts[tok] = counts.get(tok, 0) + 1
        while covered == len(wanted):
            span = pos - occurrences[left][0] + 1
            if best is None or span < best:
                best = span
            left_tok = occurrences[left][1]
            counts[left_tok] -= 1
            if counts[left_tok] == 0:
                covered -= 1
            left += 1
    return best


def _annotated_pool(index: Any, query: str, terms: list[str], *,
                    pool: int, window: int,
                    ranking: str) -> list[dict[str, Any]]:
    hits = index.search(query, limit=pool, ranking=ranking)
    annotated = []
    for rank, hit in enumerate(hits):
        entry = index.get(hit["source"], hit["id"]) or {}
        span = field = None
        if len(terms) >= 2:
            for name in ("title", "body"):
                candidate = _min_span(
                    _tokens(entry.get(name, "")), terms)
                if candidate is not None and (
                        span is None or candidate < span):
                    span, field = candidate, name
        annotated.append({
            **hit,
            "baseline_rank": rank,
            "proximity_span": span,
            "proximity_match": span is not None and span <= window,
            "proximity_field": field,
        })
    return annotated


def search_proximity(index: Any, query: str, *, limit: int = 10,
                     pool: int = 50, window: int = 8,
                     ranking: str = "current"
                     ) -> list[dict[str, Any]]:
    """Baseline pool, close-but-not-phrase hits first.  Opt-in."""
    terms = _validate(query, limit, pool, window, ranking)
    candidates = _annotated_pool(index, query, terms, pool=pool,
                                 window=window, ranking=ranking)
    close = sorted((h for h in candidates if h["proximity_match"]),
                   key=lambda h: (h["proximity_span"],
                                  h["baseline_rank"]))
    rest = [h for h in candidates if not h["proximity_match"]]
    return (close + rest)[:limit]


def proximity_audit(index: Any, query: str, *, limit: int = 10,
                    pool: int = 50, window: int = 8,
                    ranking: str = "current") -> dict[str, Any]:
    """Proximity-match counts: baseline top-k vs reranked top-k."""
    terms = _validate(query, limit, pool, window, ranking)
    candidates = _annotated_pool(index, query, terms, pool=pool,
                                 window=window, ranking=ranking)
    reranked = search_proximity(index, query, limit=limit, pool=pool,
                                window=window, ranking=ranking)
    baseline = candidates[:limit]
    return {
        "pool_size": len(candidates),
        "limit": limit,
        "window": window,
        "pool_proximity_matches": sum(
            h["proximity_match"] for h in candidates),
        "baseline_topk_matches": sum(
            h["proximity_match"] for h in baseline),
        "proximity_topk_matches": sum(
            h["proximity_match"] for h in reranked),
        "baseline_ids": [h["id"] for h in baseline],
        "proximity_ids": [h["id"] for h in reranked],
        "order_changed": [h["id"] for h in baseline]
        != [h["id"] for h in reranked],
    }
