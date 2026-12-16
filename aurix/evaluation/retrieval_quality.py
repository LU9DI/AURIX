"""Measured retrieval quality: precision/recall/MRR over labelled cases.

Backlog origin: README Roadmap item 5 ("persistent memory and measured
retrieval quality") and docs/ARCHITECTURE.md ("Add vector search only after
retrieval benchmarks justify its complexity and cost"). This is that
benchmark harness: any search callable returning ranked record ids can be
measured against labelled relevant sets, so a future vector/hybrid change
must beat the lexical baseline on numbers, not on assertion.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any


def evaluate_retrieval(
    search: Callable[[str, int], Sequence[int]],
    cases: Sequence[Mapping[str, Any]],
    *,
    k: int = 5,
) -> dict[str, Any]:
    """Score ranked retrieval against labelled relevant-id sets.

    Each case: {"query": str, "relevant": [ids]}. Metrics per case and
    averaged: precision@k, recall@k, reciprocal rank of the first relevant
    hit, and hit@k. Duplicate ids in a ranking count once, at first rank.
    """
    if not callable(search):
        raise ValueError("search must be callable")
    if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= 100:
        raise ValueError("k must be an integer between 1 and 100")
    if isinstance(cases, (str, bytes)) or not cases or len(cases) > 1000:
        raise ValueError("cases must contain 1-1000 labelled queries")
    per_case: list[dict[str, Any]] = []
    for case in cases:
        if not isinstance(case, Mapping):
            raise ValueError("each case must be a mapping with query/relevant")
        query = case.get("query")
        relevant = case.get("relevant")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("each case requires a non-empty query")
        if (
            not isinstance(relevant, (list, tuple, set))
            or not relevant
            or any(isinstance(i, bool) or not isinstance(i, int) for i in relevant)
        ):
            raise ValueError(f"Case {query!r}: relevant must be non-empty integer ids")
        relevant_set = set(relevant)
        ranked: list[int] = []
        seen: set[int] = set()
        # Bound raw consumption: a search returning an unbounded or
        # malformed ranking must fail loudly, not hang or silently
        # score non-integer ids (e.g. True == 1) as hits.
        returned = search(query, k)
        if isinstance(returned, (str, bytes)):
            raise ValueError(f"Case {query!r}: search must return integer ids")
        try:
            iterator = iter(returned)
        except TypeError:
            raise ValueError(
                f"Case {query!r}: search must return integer ids"
            ) from None
        for raw_count, record_id in enumerate(iterator, start=1):
            if raw_count > 10_000:
                raise ValueError(
                    f"Case {query!r}: search returned over 10000 ids"
                )
            if isinstance(record_id, bool) or not isinstance(record_id, int):
                raise ValueError(
                    f"Case {query!r}: search must return integer ids"
                )
            if record_id not in seen:
                seen.add(record_id)
                ranked.append(record_id)
        top = ranked[:k]
        hits = [record_id for record_id in top if record_id in relevant_set]
        first_rank = next(
            (rank for rank, record_id in enumerate(top, start=1)
             if record_id in relevant_set),
            None,
        )
        per_case.append(
            {
                "query": query,
                "relevant": sorted(relevant_set),
                "ranked": top,
                "precision_at_k": len(hits) / k,
                "recall_at_k": len(hits) / len(relevant_set),
                "reciprocal_rank": 1.0 / first_rank if first_rank else 0.0,
                "hit_at_k": bool(hits),
            }
        )
    count = len(per_case)
    return {
        "k": k,
        "cases": count,
        "precision_at_k": round(sum(c["precision_at_k"] for c in per_case) / count, 4),
        "recall_at_k": round(sum(c["recall_at_k"] for c in per_case) / count, 4),
        "mrr": round(sum(c["reciprocal_rank"] for c in per_case) / count, 4),
        "hit_rate_at_k": round(sum(c["hit_at_k"] for c in per_case) / count, 4),
        "per_case": [
            {
                **case,
                "precision_at_k": round(case["precision_at_k"], 4),
                "recall_at_k": round(case["recall_at_k"], 4),
                "reciprocal_rank": round(case["reciprocal_rank"], 4),
            }
            for case in per_case
        ],
        "limitations": [
            "Labelled cases are only as representative as their author; "
            "small synthetic sets measure the harness, not production quality.",
        ],
    }
