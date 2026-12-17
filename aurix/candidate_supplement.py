"""Opt-in candidate supplement for thin AND results + audit.

Gap (candidate generation, the measured bottleneck): the active
baseline ``candidates="relaxed"`` only falls back to OR when the
AND set is *empty*.  A thin AND -- 1..limit-1 hits, e.g. one
document containing every query term -- is returned as-is, so
documents matching all but one term never become candidates at
all, however relevant.  Existing slices do not cover this:
temporal dedupe (#162) collapses copies inside the candidate
set, multi-hop (#163) expands from stage-1 hits, typo rescue
(#164) only fires on empty results, phrase rerank (#165) only
reorders the baseline pool, exclude-before-relaxed (#166) only
removes keys before the empty check.

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical -- this module runs only when a caller asks):

1. Baseline AND first, unchanged order.  Empty AND keeps the
   existing relaxed behaviour untouched (no double fallback);
   AND with at least ``min_candidates`` hits is returned as-is.
2. Only a thin AND (``0 < and_count < min_candidates``) is
   supplemented, from per-term searches over the query terms
   present in the vocabulary.  A supplement candidate must match
   at least ``min_matched`` distinct query terms (default quorum
   ``n - 1``: all but one), so one-term noise cannot flood the
   freed slots the way a naive OR would.  Supplements rank by
   matched-term count, then summed per-term score, then
   ``(source, id)`` -- deterministic, and always after every AND
   hit, so no baseline hit is ever displaced.
3. Every hit is annotated ``candidate_origin``
   (``"and"``/``"supplement"``/``"relaxed"``), ``matched_terms``
   and ``query_term_count`` for auditability.  Supplement
   ``score`` is the sum of its per-term scores and is not
   comparable to AND scores; origin, not score, decides order.

Bounded work: at most 20 unique query terms, per-term pool at
most 100 hits (a partial-match document ranked below ``pool``
for every single term is missed -- the audit reports pool size
so the bound is visible, never silent).

Evidence and the pre-registered gate live in
docs/CANDIDATE_SUPPLEMENT.md; promotion to any default needs a
real consenting corpus and Lucas's decision, exactly like bm25.
"""

from __future__ import annotations

from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_MAX_TERMS = 20


def _validate(query: Any, limit: int, min_candidates: int | None,
              ranking: str, pool: int,
              min_matched: int | None) -> int:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if min_candidates is None:
        min_candidates = limit
    if type(min_candidates) is not int or not (
            1 <= min_candidates <= 100):
        raise ValueError("min_candidates must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    if type(pool) is not int or not 10 <= pool <= 100:
        raise ValueError("pool must be an int in 10..100")
    if min_matched is not None and (
            type(min_matched) is not int or min_matched < 1):
        raise ValueError("min_matched must be an int >= 1")
    return min_candidates


def _annotate(hits: list[dict[str, Any]], origin: str,
              matched: int, term_count: int
              ) -> list[dict[str, Any]]:
    return [{**hit, "candidate_origin": origin,
             "matched_terms": matched,
             "query_term_count": term_count} for hit in hits]


def _supplement_pool(index: Any, present_terms: list[str],
                     and_keys: set[tuple[str, str]], *,
                     ranking: str, pool: int
                     ) -> list[dict[str, Any]]:
    """Partial-match candidates from per-term searches.

    Returns every non-AND document matching at least one present
    term, annotated with its matched-term count, ranked by
    matched count then summed per-term score then (source, id).
    The quorum filter is the caller's; the audit needs the full
    histogram.
    """
    aggregated: dict[tuple[str, str], dict[str, Any]] = {}
    for term in present_terms:
        for hit in index.search(term, limit=pool, ranking=ranking,
                                candidates="and"):
            key = (hit["source"], hit["id"])
            if key in and_keys:
                continue
            entry = aggregated.get(key)
            if entry is None:
                entry = aggregated[key] = {
                    "source": hit["source"], "id": hit["id"],
                    "title": hit["title"], "score": 0,
                    "matched_terms": 0}
            entry["matched_terms"] += 1
            entry["score"] += hit["score"]
    ranked = sorted(
        aggregated.values(),
        key=lambda h: (-h["matched_terms"], -h["score"],
                       h["source"], h["id"]))
    for hit in ranked:
        hit["score"] = round(hit["score"], 4)
    return ranked


def _analyze(index: Any, query: str, *, ranking: str, pool: int,
             min_matched: int | None) -> dict[str, Any]:
    report = index.vocabulary_report(query)
    terms = report["terms"]
    if len(terms) > _MAX_TERMS:
        raise ValueError(
            f"query must have at most {_MAX_TERMS} unique terms")
    present = report["present_terms"]
    and_hits = index.search(query, limit=100, ranking=ranking,
                            candidates="and") if present else []
    quorum = None
    supplements: list[dict[str, Any]] = []
    if len(present) >= 2 and and_hits:
        quorum = (min_matched if min_matched is not None
                  else max(1, len(present) - 1))
        if quorum >= len(present):
            raise ValueError(
                "min_matched must be below the present term count")
        and_keys = {(h["source"], h["id"]) for h in and_hits}
        supplements = _supplement_pool(
            index, present, and_keys, ranking=ranking, pool=pool)
    return {"report": report, "present": present,
            "and_hits": and_hits, "quorum": quorum,
            "supplements": supplements}


def search_supplemented(index: Any, query: str, *,
                        limit: int = 10,
                        min_candidates: int | None = None,
                        ranking: str = "current",
                        pool: int = 100,
                        min_matched: int | None = None
                        ) -> list[dict[str, Any]]:
    """Baseline AND, supplemented only when it is thin.  Opt-in."""
    min_candidates = _validate(query, limit, min_candidates,
                               ranking, pool, min_matched)
    state = _analyze(index, query, ranking=ranking, pool=pool,
                     min_matched=min_matched)
    term_count = len(state["report"]["terms"])
    and_hits = state["and_hits"]
    if not and_hits:
        # Empty AND: the existing relaxed fallback already owns
        # this case; return it untouched, never supplement twice.
        base = index.search(query, limit=limit, ranking=ranking,
                            candidates="relaxed")
        return _annotate(base, "relaxed",
                         len(state["present"]), term_count)
    head = _annotate(and_hits, "and", len(state["present"]),
                     term_count)
    if len(and_hits) >= min_candidates or state["quorum"] is None:
        return head[:limit]
    quorum = state["quorum"]
    tail = [{**hit, "candidate_origin": "supplement",
             "query_term_count": term_count}
            for hit in state["supplements"]
            if hit["matched_terms"] >= quorum]
    return (head + tail)[:limit]


def candidate_audit(index: Any, query: str, *,
                    min_candidates: int = 10,
                    ranking: str = "current",
                    pool: int = 100,
                    min_matched: int | None = None
                    ) -> dict[str, Any]:
    """Candidate-generation audit for one query; searches only.

    Names the situation a caller cannot see from hits alone:
    whether the AND set is empty (relaxed owns it), thin
    (supplement would fire) or full, the quorum that would
    apply, how many partial-match candidates exist at each
    matched-term count, and how many pass the quorum.  Counts
    are bounded by the per-term ``pool`` and the 100-hit AND
    cap; ``and_count_capped`` says when the cap binds.
    """
    min_candidates = _validate(query, 10, min_candidates,
                               ranking, pool, min_matched)
    state = _analyze(index, query, ranking=ranking, pool=pool,
                     min_matched=min_matched)
    and_count = len(state["and_hits"])
    histogram: dict[str, int] = {}
    for hit in state["supplements"]:
        key = str(hit["matched_terms"])
        histogram[key] = histogram.get(key, 0) + 1
    quorum = state["quorum"]
    return {
        "terms": state["report"]["terms"],
        "present_terms": state["present"],
        "oov_terms": state["report"]["oov_terms"],
        "and_count": and_count,
        "and_count_capped": and_count >= 100,
        "empty_and": and_count == 0,
        "thin_and": 0 < and_count < min_candidates,
        "min_candidates": min_candidates,
        "quorum": quorum,
        "supplement_pool_size": len(state["supplements"]),
        "matched_histogram": histogram,
        "supplement_eligible": (
            sum(1 for h in state["supplements"]
                if h["matched_terms"] >= quorum)
            if quorum is not None else 0),
        "pool_per_term": pool,
    }
