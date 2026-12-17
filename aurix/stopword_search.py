"""Opt-in stopword rescue for natural-language queries.

Gap: a natural query ("o que e a vacina para a campanha no
posto") carries stopwords absent from the documents, so the AND
set empties and the relaxed fallback degrades to OR over the
content terms, where a one-term repeater beats a document with
every content term.  The spent holdout measured the signal
(docs/RANKING_ALTERNATIVES_HOLDOUT.md: stopwords in OR cut median
candidates 276->124, nDCG 0.3165->0.3193) but no product module
exists; temporal dedupe (#162), multi-hop (#163), typo (#164),
phrase (#165), exclude (#166), thin-AND supplement (#167), MMR
(#169) and proximity (#170) do not address query stopwords.

Design (opt-in only; ``ContentIndex.search`` and every default are
byte-identical).  Rescue-only, no regression by construction:

1. Original AND non-empty -> baseline result, annotated.
2. Original AND empty, removable stopwords present, and the
   stopword-stripped AND non-empty -> that AND (same ranking),
   annotated ``stopword_rescue=True``.
3. Anything else -> baseline relaxed result, annotated.

The closed PT/EN list holds articles/prepositions/conjunctions/
pronouns only; negations (``sem``, ``nao``, ``not``, ``no``,
``nunca``) are never removed.  Bounded: at most 20 distinct query
terms, limit 1..100.  Evidence/gate: docs/STOPWORD_RESCUE.md;
promotion needs a real consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

STOPWORDS = frozenset("""
a ao aos as com como da das de do dos e ela ele em entre era essa
esse esta este eu foi ha isso ja lhe mais mas me meu minha na nas
nem nos o os ou para pela pelas pelo pelos por qual quando que se
ser seu sua sao tambem te um uma uns umas voce voces
an and are as at be by for from has have how in is it its of on or
that the their they this to was we what when where which who will
with you your
""".split())


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _validate(query: Any, limit: int, ranking: str) -> list[str]:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > 20:
        raise ValueError("query must have at most 20 unique terms")
    return terms


def _split(terms: list[str]) -> tuple[list[str], list[str]]:
    kept = [t for t in terms if t not in STOPWORDS]
    removed = [t for t in terms if t in STOPWORDS]
    return kept, removed


def search_stopwords(index: Any, query: str, *, limit: int = 10,
                     ranking: str = "current"
                     ) -> list[dict[str, Any]]:
    """Baseline, unless stopwords emptied the AND and stripping
    them restores a non-empty AND.  Opt-in."""
    terms = _validate(query, limit, ranking)
    kept, removed = _split(terms)
    rescue = False
    hits: list[dict[str, Any]] = []
    if removed and kept:
        original_and = index.search(query, limit=1, ranking=ranking,
                                    candidates="and")
        if not original_and:
            stripped = index.search(" ".join(kept), limit=limit,
                                    ranking=ranking,
                                    candidates="and")
            if stripped:
                hits, rescue = stripped, True
    if not rescue:
        hits = index.search(query, limit=limit, ranking=ranking)
    return [{**hit, "stopword_rescue": rescue,
             "removed_stopwords": removed if rescue else [],
             "effective_query": " ".join(kept) if rescue else query}
            for hit in hits]


def stopword_audit(index: Any, query: str, *, limit: int = 10,
                   ranking: str = "current") -> dict[str, Any]:
    """What the rescue would do, without changing any result."""
    terms = _validate(query, limit, ranking)
    kept, removed = _split(terms)
    hits = search_stopwords(index, query, limit=limit,
                            ranking=ranking)
    baseline = index.search(query, limit=limit, ranking=ranking)
    return {
        "removed_stopwords": removed,
        "kept_terms": kept,
        "rescue_applied": bool(hits and hits[0]["stopword_rescue"]),
        "baseline_ids": [h["id"] for h in baseline],
        "result_ids": [h["id"] for h in hits],
        "order_changed": [h["id"] for h in baseline]
        != [h["id"] for h in hits],
    }
