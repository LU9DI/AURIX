"""Opt-in PT-BR morphological rescue over ``ContentIndex``.

Gap: accent/case folding already exists (``_tokens``), and typo
rescue (#164) only fires on an empty baseline within edit
distance 2.  Portuguese inflection routinely exceeds that --
``navegando configuracoes`` vs a document saying ``navegar
configuracao`` is distance 3+ per term -- and when one query term
is exact and the other is flexed, the AND set empties and the
relaxed fallback ranks by the exact term alone, so the document
carrying both concepts can fall out of the top-k while typo
rescue correctly does nothing (baseline non-empty).  English
``stem_lite`` in evaluation/ranking_alternatives is not served
and does not cover PT plural/gender/verb inflection.

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical -- this module runs only when a caller asks):

1. A query whose AND set is non-empty is returned untouched;
   a working query is never rewritten, and a term already in
   the vocabulary is never transformed (exact lexeme wins:
   ``seguro`` the noun is not conflated with ``segura``).
2. Only out-of-vocabulary terms generate morphological
   variants (plural/gender/gerund/participle/past/infinitive/
   nominalisation/adverb/diminutive suffix rules, both
   directions).  A variant is used only when it actually
   exists in the index vocabulary and exactly ONE variant
   exists -- two real variants (``seguras`` -> ``segura`` and
   ``seguro``) is ambiguity, left alone rather than guessed.
3. The transformed query must produce a non-empty AND set.
   Empty baseline: those hits are the rescue.  Non-empty
   relaxed baseline: rescue hits are additive only, at most
   ``floor(limit * 3 / 10)`` slots intercalated B,B,R, so the
   baseline keeps the majority of slots and its order (the
   substitution failure measured in docs/STOPWORD_ADDITIVE_
   AZTI20.md is not repeated).  Anything else returns the
   baseline annotated, unchanged.

Bounded: at most 20 distinct query terms, at most 24 variants
per term, one vocabulary probe per OOV term.  Evidence/gate:
docs/PT_MORPHOLOGY.md; promotion needs a real consenting
corpus and Lucas's decision, exactly like bm25/typo.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_MAX_VARIANTS = 24

# (suffix, replacements) on accent-folded terms.  Declared from
# PT morphology, not tuned on any corpus; every candidate is
# filtered against the real index vocabulary and ambiguity
# (more than one real variant) refuses the transform.
_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    # irregular plural <-> singular
    ("oes", ("ao",)), ("aes", ("ao",)),
    ("ao", ("oes", "aos")),
    ("ais", ("al",)), ("eis", ("el",)), ("ois", ("ol",)),
    ("al", ("ais",)), ("el", ("eis",)), ("ol", ("ois",)),
    ("ens", ("em",)), ("em", ("ens",)),
    # verb: gerund / participle / past / conditional -> infinitive
    ("ando", ("ar",)), ("endo", ("er",)), ("indo", ("ir",)),
    ("ados", ("ar",)), ("adas", ("ar",)),
    ("ado", ("ar",)), ("ada", ("ar",)),
    ("idos", ("er", "ir")), ("idas", ("er", "ir")),
    ("ido", ("er", "ir")), ("ida", ("er", "ir")),
    ("aram", ("ar",)), ("eram", ("er",)), ("iram", ("ir",)),
    ("avam", ("ar",)), ("ava", ("ar",)),
    ("aria", ("ar",)), ("eria", ("er",)), ("iria", ("ir",)),
    ("amos", ("ar",)), ("emos", ("er",)), ("imos", ("ir",)),
    ("ou", ("ar",)), ("eu", ("er",)), ("iu", ("ir",)),
    # infinitive -> conjugated / nominalised forms in documents
    ("ar", ("ando", "ado", "ou", "aram", "acao", "atura")),
    ("er", ("endo", "ido", "eu")),
    ("ir", ("indo", "ido", "iu")),
    # nominalisation -> infinitive
    ("acao", ("ar",)), ("atura", ("ar",)),
    # adverb / diminutive -> base adjective/noun
    ("amente", ("o", "a")), ("mente", ("",)),
    ("inha", ("a",)), ("inho", ("o",)),
    # gender
    ("as", ("os", "o")), ("os", ("as", "a")),
    ("a", ("o", "ar")), ("o", ("a",)),
    # regular plural <-> singular
    ("es", ("",)), ("s", ("",)),
)


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def pt_variants(term: str) -> tuple[str, ...]:
    """Morphological variant candidates for a folded PT term.

    Pure and deterministic; candidates are hypotheses only --
    callers must filter them against a real vocabulary.
    """
    if not term.isalpha() or len(term) < 3:
        return ()
    out: set[str] = set()
    for suffix, replacements in _RULES:
        if term.endswith(suffix) and len(term) - len(suffix) >= 2:
            stem = term[:-len(suffix)]
            for replacement in replacements:
                candidate = stem + replacement
                if candidate != term and len(candidate) >= 3:
                    out.add(candidate)
    # Regular plural formation for a singular query term.
    if term[-1] in "aeiou":
        out.add(term + "s")
    elif term[-1] in "rz":
        out.add(term + "es")
    return tuple(sorted(out))[:_MAX_VARIANTS]


def morphology_map(index: Any, query: str) -> dict[str, str]:
    """Unambiguous OOV -> in-vocabulary variant map for ``query``."""
    report = index.vocabulary_report(query)
    mapping: dict[str, str] = {}
    for term in report["oov_terms"]:
        variants = pt_variants(term)
        if not variants:
            continue
        probe = index.vocabulary_report(" ".join(variants))
        present = probe["present_terms"]
        if len(present) == 1:
            mapping[term] = present[0]
    return mapping


def _validate(query: Any, limit: int, ranking: str,
              candidates: str) -> list[str]:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ("and", "relaxed"):
        raise ValueError("candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError("query must have at most 20 unique terms")
    return terms


def search_pt_morphology(index: Any, query: str, *,
                         limit: int = 10,
                         ranking: str = "current",
                         candidates: str = "relaxed"
                         ) -> list[dict[str, Any]]:
    """Baseline search with PT morphological rescue.  Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "pt_morphology": False,
                  "morphology_map": {}} for hit in baseline]
    if candidates == "relaxed":
        and_hits = index.search(query, limit=1, ranking=ranking,
                                candidates="and")
        if and_hits:
            return untouched
    elif baseline:
        return untouched
    mapping = morphology_map(index, query)
    if not mapping:
        return untouched
    transformed = " ".join(mapping.get(term, term) for term in terms)
    rescue = index.search(transformed, limit=100, ranking=ranking,
                          candidates="and")
    if not rescue:
        return untouched
    rescued = [{**hit, "pt_morphology": True,
                "morphology_map": dict(mapping),
                "transformed_query": transformed}
               for hit in rescue]
    if not baseline:
        return rescued[:limit]
    budget = (limit * 3) // 10
    if budget == 0:
        return untouched
    seen = {(hit["source"], hit["id"]) for hit in baseline}
    fresh = [hit for hit in rescued
             if (hit["source"], hit["id"]) not in seen]
    if not fresh:
        return untouched
    out: list[dict[str, Any]] = []
    base_iter = iter(untouched)
    fresh_iter = iter(fresh[:budget])
    # Intercalate B,B,R; baseline keeps majority slots and order.
    while len(out) < limit:
        progressed = False
        for _ in range(2):
            hit = next(base_iter, None)
            if hit is not None and len(out) < limit:
                out.append(hit)
                progressed = True
        hit = next(fresh_iter, None)
        if hit is not None and len(out) < limit:
            out.append(hit)
            progressed = True
        if not progressed:
            break
    return out
