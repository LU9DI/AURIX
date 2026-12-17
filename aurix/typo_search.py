"""Opt-in typo-tolerant search over ``ContentIndex``.

Problem (recorded bottleneck, docs/BEIR_NFCORPUS_HOLDOUT.md):
all-OOV queries return ``[]`` under every ranking/candidate mode
(14/200 holdout, 11/123 reserved, both spent).  ``suggest_terms``
already names the closest real vocabulary terms but deliberately
never applies them, so a caller that wants did-you-mean rescue
must re-implement the policy -- and can easily apply it where it
harms (rewriting queries that already work, or guessing between
equally close terms).

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical -- this module runs only when a caller asks):

1. Baseline first: the ordinary search.  A non-empty result is
   returned untouched (annotated ``typo_corrected=False``); a
   working query is never rewritten.
2. Only an empty baseline may be corrected, via the existing
   ``suggest_terms`` (real vocabulary only, bounded Levenshtein).
   A term is corrected only when exactly ONE vocabulary term sits
   at the minimal distance -- an ambiguous typo (equally close to
   two real terms) is left alone rather than guessed.
3. The corrected query is searched once; hits carry
   ``typo_corrected=True``, the ``corrections`` mapping and the
   ``corrected_query`` for auditability.  No correction, or a
   still-empty corrected search, returns ``[]`` -- relevance is
   never invented.

Evidence and the pre-registered gate live in
docs/TYPO_CORRECTION.md; promotion to any default needs a real
consenting corpus and Lucas's decision, exactly like bm25.
"""

from __future__ import annotations

from typing import Any


def corrections_for(index: Any, query: str) -> dict[str, str]:
    """Unambiguous OOV -> vocabulary corrections for ``query``."""
    corrections: dict[str, str] = {}
    for term, options in index.suggest_terms(query, limit=3).items():
        if not options:
            continue
        best_distance = options[0]["distance"]
        closest = [o["term"] for o in options
                   if o["distance"] == best_distance]
        if len(closest) == 1:
            corrections[term] = closest[0]
    return corrections


def search_typo_corrected(index: Any, query: str, *,
                          limit: int = 10,
                          ranking: str = "current",
                          candidates: str = "relaxed"
                          ) -> list[dict[str, Any]]:
    """Baseline search, rescuing only an empty result.  Opt-in."""
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    if baseline:
        return [{**hit, "typo_corrected": False, "corrections": {}}
                for hit in baseline]
    corrections = corrections_for(index, query)
    if not corrections:
        return []
    report = index.vocabulary_report(query)
    corrected_terms = [corrections.get(term, term)
                       for term in report["terms"]]
    corrected_query = " ".join(corrected_terms)
    hits = index.search(corrected_query, limit=limit,
                        ranking=ranking, candidates=candidates)
    return [{**hit, "typo_corrected": True,
             "corrections": dict(corrections),
             "corrected_query": corrected_query} for hit in hits]
