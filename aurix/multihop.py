"""Opt-in two-stage multi-hop expansion over ``ContentIndex``.

Problem (Gemini idea, 2026-12-16): single-pass relaxed retrieval
recovers a document that shares terms with the query, but a
two-hop question needs evidence fragmented across documents --
the second support often shares NO term with the query, only a
bridge entity named in the first support.  No single-pass
candidate mode can return a document with zero query terms.

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical to before -- this module is never called
unless a caller asks for it):

1. Stage 1: the ordinary search (active baseline by default).
2. Bridge terms: tokens of the top-3 stage-1 hits (title+body)
   that are not query terms, occur in at least two indexed
   documents (a bridge must lead somewhere; unique tokens are
   dead ends and a topic-drift source), scored by
   ``tf * log(1 + N/df)`` weighted by stage-1 rank, top 5.
3. Stage 2: ordinary search over the bridge terms (relaxed
   fallback drops majority terms, containing drift).
4. Fusion: reciprocal-rank fusion (k=60) of both lists.
   Stage-2-only hits are annotated ``hop=2`` with the
   ``bridge_terms`` that produced them, for auditability.

Nothing is deleted, re-ranked in the index, or promoted: this
is a caller-side wrapper.  Evidence and the pre-registered
gate live in docs/MULTIHOP_EXPANSION.md; promotion to any
default needs a real consenting corpus and Lucas's decision,
exactly like bm25.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_STOP = {
    "a", "ao", "aos", "as", "com", "da", "das", "de", "do", "dos",
    "e", "em", "na", "nas", "no", "nos", "o", "os", "para", "por",
    "que", "se", "um", "uma", "and", "for", "in", "of", "on",
    "the", "to", "with",
}


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def bridge_terms(index: Any, query: str, hits: list[dict[str, Any]],
                 *, bridge_docs: int = 3,
                 max_terms: int = 5) -> list[str]:
    """Rare shared tokens of the top hits, best first."""
    entries = index.entries()
    n = len(entries)
    if not n or not hits:
        return []
    df: Counter = Counter()
    for entry in entries:
        df.update(set(_tokens(entry["title"])
                      + _tokens(entry["body"])))
    query_terms = set(_tokens(query))
    scores: Counter = Counter()
    for rank, hit in enumerate(hits[:bridge_docs]):
        entry = index.get(hit["source"], hit["id"])
        if entry is None:
            continue
        tf = Counter(_tokens(entry["title"]) + _tokens(entry["body"]))
        for term, count in tf.items():
            if (term in query_terms or term in _STOP
                    or len(term) < 3 or df[term] < 2):
                continue
            scores[term] += (count * math.log(1 + n / df[term])
                             / (rank + 1))
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [term for term, _ in ranked[:max_terms]]


def search_multihop(index: Any, query: str, *, limit: int = 10,
                    bridge_docs: int = 3, max_bridge_terms: int = 5,
                    ranking: str = "current",
                    candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Two-stage search; see module docstring.  Opt-in only."""
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive int")
    stage1 = index.search(query, limit=limit, ranking=ranking,
                          candidates=candidates)
    terms = bridge_terms(index, query, stage1,
                         bridge_docs=bridge_docs,
                         max_terms=max_bridge_terms)
    if not terms:
        return [{**hit, "hop": 1, "bridge_terms": []}
                for hit in stage1]
    stage2 = index.search(" ".join(terms), limit=limit,
                          ranking=ranking, candidates=candidates)
    fused: dict[tuple[str, str], dict[str, Any]] = {}
    rrf: Counter = Counter()
    first_rank: dict[tuple[str, str], int] = {}
    for hop, hits in ((1, stage1), (2, stage2)):
        for rank, hit in enumerate(hits):
            key = (hit["source"], hit["id"])
            rrf[key] += 1.0 / (60 + rank + 1)
            first_rank.setdefault(key, rank if hop == 1 else 10 ** 6)
            if key not in fused:
                fused[key] = {**hit, "hop": hop,
                              "bridge_terms": list(terms)}
    ordered = sorted(
        fused.values(),
        key=lambda h: (-rrf[(h["source"], h["id"])],
                       first_rank[(h["source"], h["id"])],
                       h["source"], h["id"]))
    return ordered[:limit]
