"""Opt-in quorum fallback for empty-AND queries.

Gap: when the AND set empties, the relaxed fallback degrades to a
pure OR -- candidate explosion where a one-term repeater outscores
a document matching nearly every term.  Existing slices do not
cover this: the thin-AND supplement (#167) only fires on a
non-empty thin AND (empty AND returns the relaxed result
untouched), stopword rescue (#171) only when stripping stopwords
restores a non-empty AND, phrase (#165)/proximity (#170)/MMR
(#169) only reorder the baseline pool, typo (#164) only corrects
OOV terms, exclude (#166) only removes keys.  Coordination as a
score multiplier inside OR was eliminated on the spent holdout
and is NOT reopened: this is an opt-in candidate filter that
falls back to the baseline, touching no ranking or default.

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical).  Only on an empty AND with at least 3 present
terms: per-term candidates (pool <= 100/term) must match at least
``n_present - 1`` distinct terms (configurable ``min_matched``,
2..n-1), ranked by matched count, summed per-term score, then
(source, id).  Optional ``fill_with_baseline`` completes a short
quorum list from the baseline top-limit instead of replacing it
whole (docs/QUORUM_ADDITIVE_FILL_DEV.md).  Empty quorum set,
non-empty AND, or fewer than 3
present terms -> baseline relaxed result, annotated.  Bounded:
at most 20 distinct query terms, limit 1..100.  Evidence/gate:
docs/QUORUM_FALLBACK.md; promotion needs a real consenting corpus
and Lucas's decision.
"""

from __future__ import annotations

from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_POOL = 100


def _validate(query: Any, limit: int, ranking: str,
              min_matched: int | None) -> None:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    if min_matched is not None and (
            type(min_matched) is not int or min_matched < 2):
        raise ValueError("min_matched must be an int >= 2")


def _analyze(index: Any, query: str, *, ranking: str,
             min_matched: int | None) -> dict[str, Any]:
    report = index.vocabulary_report(query)
    if len(report["terms"]) > 20:
        raise ValueError("query must have at most 20 unique terms")
    present = report["present_terms"]
    and_hits = index.search(query, limit=1, ranking=ranking,
                            candidates="and") if present else []
    quorum = None
    candidates: list[dict[str, Any]] = []
    if not and_hits and len(present) >= 3:
        quorum = (min_matched if min_matched is not None
                  else len(present) - 1)
        if quorum >= len(present):
            raise ValueError(
                "min_matched must be below the present term count")
        aggregated: dict[tuple[str, str], dict[str, Any]] = {}
        for term in present:
            for hit in index.search(term, limit=_POOL,
                                    ranking=ranking,
                                    candidates="and"):
                key = (hit["source"], hit["id"])
                entry = aggregated.get(key)
                if entry is None:
                    entry = aggregated[key] = {
                        "source": hit["source"], "id": hit["id"],
                        "title": hit["title"], "score": 0,
                        "matched_terms": 0}
                entry["matched_terms"] += 1
                entry["score"] += hit["score"]
        candidates = sorted(
            (e for e in aggregated.values()
             if e["matched_terms"] >= quorum),
            key=lambda h: (-h["matched_terms"], -h["score"],
                           h["source"], h["id"]))
        for hit in candidates:
            hit["score"] = round(hit["score"], 4)
    return {"present": present, "and_nonempty": bool(and_hits),
            "quorum": quorum, "candidates": candidates}


def search_quorum(index: Any, query: str, *, limit: int = 10,
                  ranking: str = "current",
                  min_matched: int | None = None,
                  fill_with_baseline: bool = False
                  ) -> list[dict[str, Any]]:
    """Baseline, unless empty AND + quorum candidates exist. Opt-in.

    ``fill_with_baseline`` (opt-in, default off = previous behavior
    byte-identical): when quorum candidates exist but number fewer
    than ``limit``, remaining slots are filled from the baseline
    top-``limit`` in baseline order, skipping (source, id) already
    shown.  Filled hits carry ``baseline_fill=True``; quorum hits
    ``baseline_fill=False``.  No document outside quorum-top-limit
    union baseline-top-limit can enter.
    """
    _validate(query, limit, ranking, min_matched)
    if type(fill_with_baseline) is not bool:
        raise ValueError("fill_with_baseline must be a bool")
    state = _analyze(index, query, ranking=ranking,
                     min_matched=min_matched)
    if state["candidates"]:
        hits = [{**hit, "quorum_applied": True,
                 "quorum": state["quorum"],
                 "present_term_count": len(state["present"])}
                for hit in state["candidates"][:limit]]
        if not fill_with_baseline:
            return hits
        for hit in hits:
            hit["baseline_fill"] = False
        if len(hits) < limit:
            seen = {(h["source"], h["id"]) for h in hits}
            for hit in index.search(query, limit=limit,
                                    ranking=ranking):
                if len(hits) >= limit:
                    break
                if (hit["source"], hit["id"]) in seen:
                    continue
                seen.add((hit["source"], hit["id"]))
                hits.append({**hit, "quorum_applied": True,
                             "quorum": state["quorum"],
                             "present_term_count":
                                 len(state["present"]),
                             "baseline_fill": True})
        return hits
    hits = index.search(query, limit=limit, ranking=ranking)
    return [{**hit, "quorum_applied": False,
             "quorum": state["quorum"],
             "present_term_count": len(state["present"])}
            for hit in hits]


def quorum_audit(index: Any, query: str, *,
                 ranking: str = "current",
                 min_matched: int | None = None) -> dict[str, Any]:
    """What the quorum fallback would do, without changing results."""
    _validate(query, 10, ranking, min_matched)
    state = _analyze(index, query, ranking=ranking,
                     min_matched=min_matched)
    return {
        "present_terms": state["present"],
        "and_nonempty": state["and_nonempty"],
        "quorum": state["quorum"],
        "quorum_candidate_count": len(state["candidates"]),
        "quorum_applied": bool(state["candidates"]),
        "pool_per_term": _POOL,
    }
