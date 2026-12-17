"""Opt-in exact-phrase reranking over ``ContentIndex``.

Gap: postings store weighted term frequency only, so term order
is invisible to ``ContentIndex.search`` -- a document repeating
the query terms scattered through the body outranks the one
containing the exact phrase once.  Existing slices do not cover
this (relaxed candidates, idf/bm25, temporal dedupe #162,
multi-hop #163, typo rescue #164).

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical -- this module runs only when a caller asks):

1. Baseline pool first: the ordinary search with a deeper
   ``pool`` limit, same ranking/candidates arguments.
2. Stable rerank of that pool only: hits containing the exact
   adjacent phrase (accent/case-folded tokens, title and body
   counted separately) come first, more occurrences first,
   baseline order preserved inside each group.  No document
   outside the baseline pool can appear.
3. Single-term queries, and pools where nothing contains the
   phrase, return the baseline order unchanged.  Hits carry
   ``phrase_match``, ``phrase_count_title``,
   ``phrase_count_body`` and ``baseline_rank`` for auditability.

Evidence and the pre-registered gate live in
docs/PHRASE_RERANK.md; promotion to any default needs a real
consenting corpus and Lucas's decision, exactly like bm25.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _phrase_count(tokens: list[str], phrase: list[str]) -> int:
    n = len(phrase)
    if n < 2 or len(tokens) < n:
        return 0
    return sum(1 for i in range(len(tokens) - n + 1)
               if tokens[i:i + n] == phrase)


def search_phrase_reranked(index: Any, query: str, *,
                           limit: int = 10,
                           pool: int = 50,
                           ranking: str = "current",
                           candidates: str = "relaxed"
                           ) -> list[dict[str, Any]]:
    """Baseline pool, exact-phrase hits first.  Opt-in."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if type(pool) is not int or not limit <= pool <= 100:
        raise ValueError("pool must be an int in limit..100")
    phrase = _tokens(query) if isinstance(query, str) else []
    baseline = index.search(query, limit=pool, ranking=ranking,
                            candidates=candidates)
    annotated = []
    for rank, hit in enumerate(baseline):
        entry = index.get(hit["source"], hit["id"]) or {}
        in_title = _phrase_count(_tokens(entry.get("title", "")),
                                 phrase)
        in_body = _phrase_count(_tokens(entry.get("body", "")),
                                phrase)
        annotated.append({**hit,
                          "phrase_match": bool(in_title or in_body),
                          "phrase_count_title": in_title,
                          "phrase_count_body": in_body,
                          "baseline_rank": rank})
    if len(phrase) < 2 or not any(h["phrase_match"]
                                  for h in annotated):
        return annotated[:limit]
    annotated.sort(key=lambda h: (not h["phrase_match"],
                                  -(2 * h["phrase_count_title"]
                                    + h["phrase_count_body"]),
                                  h["baseline_rank"]))
    return annotated[:limit]
