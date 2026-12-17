"""Opt-in bounded OR candidate generation (shadow, 2026-12-17).

Bottleneck: ``ContentIndex._relaxed_fallback`` accumulates scores
over the whole OR union of the present query terms, so a query
whose terms each match thousands of documents materialises a
scores dict of union size before the (already bounded, #177)
top-k selection runs.  Majority terms are dropped, but several
just-under-half terms still union to most of the corpus.

This module is the measurable, opt-in alternative, NOT wired
into ``search``: the default path is byte-identical and nothing
here changes ranking, candidates or promotion.  Postings are
scanned rarest-first (smallest posting first, stable for ties)
and scanning stops as soon as ``budget`` distinct candidates
have been admitted, so both the candidate dict and the scanned
work stay bounded by roughly ``budget`` plus duplicates/excludes
seen before the budget filled -- independent of union size.

Honest limits: when ``truncated`` is true the admitted set is
the rarest-term prefix of the union and scores are lower bounds
(later terms were never scanned), so result quality under
truncation is unmeasured.  When the budget covers the union the
result is exact: same candidate set and scores as full OR
accumulation.  No spent holdout (NFCorpus/FiQA/ArguAna/SQuAD)
was touched; promotion or wiring into ``search`` needs a
pre-registered gate on an untouched, licensed/consented corpus
and Lucas's decision (docs/OR_CANDIDATE_BUDGET.md).
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping, Sequence
from typing import Any

_MAX_BUDGET = 1_000_000


def bounded_or_candidates(
    postings: Sequence[Mapping[Hashable, float]],
    *,
    budget: int,
    exclude: Iterable[Hashable] = (),
) -> dict[str, Any]:
    """Admit at most ``budget`` OR candidates, rarest term first.

    Returns ``candidates`` as ``(key, score, matched_terms)``
    sorted by descending score, ties by admission order, plus
    ``scanned`` (posting entries visited), ``admitted``,
    ``truncated`` (scanning stopped before the union was
    exhausted; scores are then lower bounds) and term counts.
    """
    if type(budget) is not int or not 1 <= budget <= _MAX_BUDGET:
        raise ValueError(f"budget must be an int in 1..{_MAX_BUDGET}")
    excluded = frozenset(exclude)
    ordered = sorted(
        (p for p in postings if p), key=len)  # stable: rarest first
    scores: dict[Hashable, float] = {}
    matched: dict[Hashable, int] = {}
    admission: dict[Hashable, int] = {}
    scanned = 0
    truncated = False
    terms_scanned = 0
    for posting in ordered:
        terms_scanned += 1
        for key, score in posting.items():
            if key not in scores and key not in excluded \
                    and len(scores) >= budget:
                truncated = True
                break
            scanned += 1
            if key in excluded:
                continue
            if key not in scores:
                admission[key] = len(admission)
                scores[key] = 0.0
                matched[key] = 0
            scores[key] += score
            matched[key] += 1
        if truncated:
            break
    else:
        terms_scanned = len(ordered)
    candidates = sorted(
        ((key, scores[key], matched[key]) for key in scores),
        key=lambda item: (-item[1], admission[item[0]]))
    return {
        "candidates": candidates,
        "scanned": scanned,
        "admitted": len(scores),
        "budget": budget,
        "truncated": truncated,
        "terms_scanned": terms_scanned,
        "terms_total": len(ordered),
    }
