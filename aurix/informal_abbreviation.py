"""Opt-in PT-BR informal-abbreviation (internetês) rescue.

Gap: informal PT-BR abbreviates common words (``vc``, ``tbm``,
``hj``, ``qdo``, ``msg``, ``pfv``).  A query in one register
against a document in the other empties the AND set and the
relaxed fallback ranks by the context term alone, so the exact
document can fall out of the top-k.  No existing opt-in covers
this: acronym expansion (#187) learns only corpus-declared
parenthetical definitions, typo rescue is edit distance
(``vc`` -> ``voce`` is not a typo), PT morphology (#184) is
inflection, numeric equivalence (#185) is values, and the queued
date/identifier/query-cap/AZTI-fault/unit-conversion/roman/
compound/ordinal slices are different notations.

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical -- this module runs only when a caller asks):

1. A query whose AND set is non-empty is returned untouched;
   a working query is never rewritten.
2. Only a closed, declared table of unambiguous abbreviations
   transforms, in both directions, including two multiword full
   forms (``pfv`` <-> ``por favor``, ``dnv`` <-> ``de novo``).
3. Ambiguous forms are refused, never guessed: ``pq``
   (porque/por que), ``mt`` (muito/Mato Grosso), ``obg``
   (obrigado/obrigada), ``num`` (contraction em+um), ``q``,
   ``n``, ``s``, ``td``, ``abs``.
4. The transformed query must produce a non-empty AND set.
   Empty baseline: those hits are the rescue.  Non-empty
   relaxed baseline: rescue hits are additive only, at most
   ``floor(limit * 3 / 10)`` slots intercalated B,B,R, so the
   baseline keeps the majority of slots and its order.

Bounded: at most 20 distinct query terms, at most 3
abbreviation units, at most 16 transformed queries.  Known
limitation: the table is declared, not learned; register
mismatch outside it is not rescued.  Evidence/gate:
docs/INFORMAL_ABBREVIATION.md; promotion needs a real
consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_MAX_UNITS = 3
_MAX_TRANSFORMS = 16

# abbreviation -> full form, accent-folded index tokens.
_TABLE = {
    "vc": "voce", "vcs": "voces", "tbm": "tambem",
    "hj": "hoje", "amh": "amanha", "qdo": "quando",
    "dps": "depois", "agr": "agora", "msg": "mensagem",
    "tel": "telefone", "cmg": "comigo", "ctg": "contigo",
    "flw": "falou", "vlw": "valeu", "blz": "beleza",
    "msm": "mesmo", "ngm": "ninguem", "algm": "alguem",
    "qqr": "qualquer", "qlqr": "qualquer", "bjs": "beijos",
    "tds": "todos", "pfv": "por favor", "dnv": "de novo",
}
# Full form -> abbreviations (qqr/qlqr share one full form).
_REVERSE: dict[str, tuple[str, ...]] = {}
for _abbr, _full in _TABLE.items():
    _REVERSE[_full] = _REVERSE.get(_full, ()) + (_abbr,)


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def equivalent_forms(term: str) -> tuple[str, ...]:
    """All representations of one table entry, sorted.

    ``term`` may be an abbreviation or a full form (accented or
    not).  ``()`` for anything outside the declared table,
    including every refused ambiguous form.
    """
    if not isinstance(term, str):
        return ()
    key = " ".join(_tokens(term))
    if key in _TABLE:
        return tuple(sorted({key, _TABLE[key]}))
    if key in _REVERSE:
        return tuple(sorted({key, *_REVERSE[key]}))
    return ()


def _units(terms: list[str]) -> list[tuple[int, int, tuple]]:
    """(start, end, forms) abbreviation units in the tokens."""
    units = []
    i = 0
    while i < len(terms):
        # Multiword full forms first (contiguous phrase).
        if i + 1 < len(terms):
            phrase = f"{terms[i]} {terms[i + 1]}"
            if phrase in _REVERSE:
                units.append((i, i + 2, equivalent_forms(phrase)))
                i += 2
                continue
        if terms[i] in _TABLE or terms[i] in _REVERSE:
            units.append((i, i + 1, equivalent_forms(terms[i])))
        i += 1
    return units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-register rewrites of ``query``, original excluded.

    At most ``_MAX_TRANSFORMS`` rewrites, deterministic order;
    ``()`` when no table unit is present.
    """
    terms = _tokens(query)
    units = _units(terms)[:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(terms)
    out: list[str] = []
    for combo in itertools.product(*[u[2] for u in units]):
        pieces, cursor = [], 0
        for (start, end, _f), form in zip(units, combo):
            pieces.extend(terms[cursor:start])
            pieces.append(form)
            cursor = end
        pieces.extend(terms[cursor:])
        rewritten = " ".join(pieces)
        if rewritten != original and rewritten not in out:
            out.append(rewritten)
        if len(out) >= _MAX_TRANSFORMS:
            break
    return tuple(out)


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


def search_informal_abbreviation(index: Any, query: str, *,
                                 limit: int = 10,
                                 ranking: str = "current",
                                 candidates: str = "relaxed"
                                 ) -> list[dict[str, Any]]:
    """Baseline search with informal-abbreviation rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "informal_abbreviation": False,
                  "transformed_query": None} for hit in baseline]
    if candidates == "relaxed":
        if index.search(query, limit=1, ranking=ranking,
                        candidates="and"):
            return untouched
    elif baseline:
        return untouched
    rescued: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    for rewritten in transformed_queries(query):
        report = index.vocabulary_report(rewritten)
        if report["oov_terms"]:
            continue
        for hit in index.search(rewritten, limit=100,
                                ranking=ranking, candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append({**hit,
                                "informal_abbreviation": True,
                                "transformed_query": rewritten})
    if not rescued:
        return untouched
    if not baseline:
        return rescued[:limit]
    budget = (limit * 3) // 10
    if budget == 0:
        return untouched
    base_keys = {(h["source"], h["id"]) for h in baseline}
    fresh = [h for h in rescued
             if (h["source"], h["id"]) not in base_keys]
    if not fresh:
        return untouched
    out: list[dict[str, Any]] = []
    base_iter = iter(untouched)
    fresh_iter = iter(fresh[:budget])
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
