"""Opt-in MMR diversity rerank over the baseline candidate pool.

Gap: temporal dedupe (#162) collapses only exact-fingerprint
copies.  Near-duplicates that differ by a token or two keep every
slot they earn, so a cluster of near-identical documents can fill
the whole top-10 and push distinct relevant documents -- already
generated as candidates -- below the cut.  Multi-hop (#163), typo
(#164), phrase (#165), exclude (#166) and the thin-AND supplement
(#167) do not address pool composition.

Design (opt-in only; ``ContentIndex.search`` and every default are
byte-identical -- this module runs only when a caller asks):

1. Candidate pool = baseline ``search`` (relaxed, chosen ranking)
   with ``limit=pool``; no new candidates are invented and none
   outside the pool can enter.
2. Greedy maximal-marginal-relevance selection:
   ``lambda * (score / max_score) - (1 - lambda) * max Jaccard
   token-set similarity to already-selected hits``.  Token sets
   come from the stored title+body, accent/case-folded exactly as
   the index tokenizes.  Ties break by baseline rank, so the
   result is deterministic.
3. Guardrails: the baseline top-1 is always selected first (MMR
   never demotes the single best hit); ``lambda=1`` reproduces the
   baseline order exactly; ``pool <= limit`` returns the baseline
   order annotated.  Every hit carries ``baseline_rank``,
   ``mmr_score`` and ``max_similarity_to_selected`` for audit.

Bounded work: pool at most 100, so at most 100 token sets and
100*limit Jaccard computations per query.

Evidence and the pre-registered gate live in
docs/DIVERSITY_RERANK.md; promotion to any default needs a real
consenting corpus and Lucas's decision, exactly like bm25.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _tokens(text: str) -> set[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return set(_TOKEN_RE.findall(folded.lower()))


def _validate(query: Any, limit: int, pool: int, lambda_: float,
              ranking: str) -> None:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if type(pool) is not int or not 1 <= pool <= 100:
        raise ValueError("pool must be an int in 1..100")
    if type(lambda_) not in (int, float) or not 0.0 <= lambda_ <= 1.0:
        raise ValueError("lambda_ must be a number in 0..1")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _pool(index: Any, query: str, *, pool: int,
          ranking: str) -> list[dict[str, Any]]:
    hits = index.search(query, limit=pool, ranking=ranking)
    enriched = []
    for rank, hit in enumerate(hits):
        entry = index.get(hit["source"], hit["id"]) or {}
        enriched.append({
            **hit,
            "baseline_rank": rank,
            "_tokens": _tokens(
                f"{entry.get('title', '')} {entry.get('body', '')}"),
        })
    return enriched


def search_diverse(index: Any, query: str, *, limit: int = 10,
                   pool: int = 50, lambda_: float = 0.7,
                   ranking: str = "current"
                   ) -> list[dict[str, Any]]:
    """Baseline pool re-selected by MMR; see module docstring."""
    _validate(query, limit, pool, lambda_, ranking)
    candidates = _pool(index, query, pool=pool, ranking=ranking)
    if not candidates:
        return []
    max_score = max(h["score"] for h in candidates) or 1.0
    selected: list[dict[str, Any]] = []
    selected_tokens: list[set[str]] = []
    remaining = list(candidates)
    while remaining and len(selected) < limit:
        best = None
        for hit in remaining:
            similarity = max(
                (_jaccard(hit["_tokens"], tokens)
                 for tokens in selected_tokens), default=0.0)
            if not selected:
                # Top-1 guardrail: baseline winner first, always.
                mmr = 1.0 if hit["baseline_rank"] == 0 else -1.0
            else:
                mmr = (lambda_ * (hit["score"] / max_score)
                       - (1.0 - lambda_) * similarity)
            key = (mmr, -hit["baseline_rank"])
            if best is None or key > best[0]:
                best = (key, hit, mmr, similarity)
        _, hit, mmr, similarity = best
        remaining.remove(hit)
        selected_tokens.append(hit["_tokens"])
        selected.append({
            **{k: v for k, v in hit.items() if k != "_tokens"},
            "mmr_score": round(mmr, 4),
            "max_similarity_to_selected": round(similarity, 4),
        })
    return selected


def diversity_audit(index: Any, query: str, *, limit: int = 10,
                    pool: int = 50, lambda_: float = 0.7,
                    ranking: str = "current") -> dict[str, Any]:
    """Mean pairwise Jaccard of baseline top-k vs diverse top-k."""
    _validate(query, limit, pool, lambda_, ranking)
    candidates = _pool(index, query, pool=pool, ranking=ranking)
    token_sets = {(h["source"], h["id"]): h["_tokens"]
                  for h in candidates}

    def mean_pairwise(hits: list[dict[str, Any]]) -> float:
        sets = [token_sets[(h["source"], h["id"])] for h in hits]
        pairs = [_jaccard(sets[i], sets[j])
                 for i in range(len(sets))
                 for j in range(i + 1, len(sets))]
        return round(sum(pairs) / len(pairs), 4) if pairs else 0.0

    baseline = candidates[:limit]
    diverse = search_diverse(index, query, limit=limit, pool=pool,
                             lambda_=lambda_, ranking=ranking)
    return {
        "pool_size": len(candidates),
        "limit": limit,
        "lambda": lambda_,
        "baseline_mean_pairwise_similarity": mean_pairwise(baseline),
        "diverse_mean_pairwise_similarity": mean_pairwise(diverse),
        "baseline_ids": [h["id"] for h in baseline],
        "diverse_ids": [h["id"] for h in diverse],
        "top1_preserved": bool(baseline and diverse
                               and baseline[0]["id"]
                               == diverse[0]["id"]),
    }
