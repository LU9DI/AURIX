"""Opt-in PT-BR numeric-equivalence rescue over ``ContentIndex``.

Gap: tokenisation splits on punctuation, so a document saying
``1.000 reais`` is indexed as ``1`` + ``000`` and ``1 mil
reais`` / ``dois mil`` carry no digit token at all, while a
query saying ``1000 reais`` (or ``2 parcelas`` against ``duas
parcelas``) empties the AND set and the relaxed fallback ranks
by the non-numeric term alone -- the document carrying the
exact value can fall out of the top-k.  No existing opt-in
covers value equivalence: typo rescue is edit distance,
PT morphology (#184) is inflection, and the number-word list
in ``host.py`` serves only revocation comparison, never
retrieval.

Design (opt-in only; ``ContentIndex.search`` and every
default are byte-identical -- this module runs only when a
caller asks):

1. A query whose AND set is non-empty is returned untouched;
   a working query is never rewritten.
2. Only numeric units generate equivalent representations of
   the SAME value, by declared PT-BR convention (``.`` groups
   thousands, ``mil``/``milhao`` scale, number words 2..100):
   ``1000`` <-> ``1 000`` (tokens of ``1.000``) <-> ``1 mil``;
   ``2 mil`` / ``dois mil`` <-> ``2000`` <-> ``2 000``;
   ``2`` <-> ``dois``/``duas``.  Unlike morphology, an
   in-vocabulary numeric term may still transform -- the
   value is exact, there is no lexeme to conflate -- but the
   additive budget below protects the baseline.  Multiple
   equivalent forms in the vocabulary are not ambiguity
   (same value): their AND hits are unioned.
3. Guards: leading-zero terms (``007``, ``000``) are codes,
   never values; ``um``/``uma`` are articles, never the
   numeral 1; digit terms over 9 digits are identifiers.
4. The transformed query must produce a non-empty AND set.
   Empty baseline: those hits are the rescue.  Non-empty
   relaxed baseline: rescue hits are additive only, at most
   ``floor(limit * 3 / 10)`` slots intercalated B,B,R, so the
   baseline keeps the majority of slots and its order.

Bounded: at most 20 distinct query terms, at most 3 numeric
units, at most 16 transformed queries.  Known limitation:
AND has no adjacency, so ``1`` and ``000`` in unrelated
positions can false-rescue; hits are annotated and capped.
Evidence/gate: docs/NUMERIC_EQUIVALENCE.md; promotion needs
a real consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_GROUPED_RE = re.compile(r"\b\d{1,3}(?:\.\d{3})+\b")
_MAX_TERMS = 20
_MAX_UNITS = 3
_MAX_TRANSFORMS = 16

_WORDS = {
    2: ("dois", "duas"), 3: ("tres",), 4: ("quatro",),
    5: ("cinco",), 6: ("seis",), 7: ("sete",), 8: ("oito",),
    9: ("nove",), 10: ("dez",), 11: ("onze",), 12: ("doze",),
    13: ("treze",), 14: ("quatorze", "catorze"),
    15: ("quinze",), 16: ("dezesseis",), 17: ("dezessete",),
    18: ("dezoito",), 19: ("dezenove",), 20: ("vinte",),
    30: ("trinta",), 40: ("quarenta",), 50: ("cinquenta",),
    60: ("sessenta",), 70: ("setenta",), 80: ("oitenta",),
    90: ("noventa",), 100: ("cem",),
}
_WORD_VALUE = {w: v for v, ws in _WORDS.items() for w in ws}
_SCALES = {"mil": 1_000, "milhao": 1_000_000,
           "milhoes": 1_000_000}


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _grouped(value: int) -> str:
    digits = str(value)
    parts = []
    while len(digits) > 3:
        parts.append(digits[-3:])
        digits = digits[:-3]
    parts.append(digits)
    return " ".join(reversed(parts))


def equivalent_forms(value: int) -> tuple[str, ...]:
    """Representations of ``value`` as index token strings.

    Pure and deterministic; every form denotes exactly the
    same integer under PT-BR convention.
    """
    if type(value) is not int or not 0 <= value <= 999_999_999:
        return ()
    forms = {str(value)}
    if value >= 1000:
        forms.add(_grouped(value))
    if value >= 1000 and value % 1000 == 0 and value < 1_000_000:
        forms.add(f"{value // 1000} mil")
    if value >= 1_000_000 and value % 1_000_000 == 0:
        n = value // 1_000_000
        forms.add(f"{n} milhao" if n == 1 else f"{n} milhoes")
    forms.update(_WORDS.get(value, ()))
    return tuple(sorted(forms))


def _plain_digit(term: str) -> int | None:
    if not term.isdigit() or len(term) > 9:
        return None
    if len(term) > 1 and term.startswith("0"):
        return None  # code, not a value
    return int(term)


def _units(terms: list[str]) -> list[tuple[int, int, int]]:
    """(start, end, value) numeric units in the token list."""
    units = []
    i = 0
    while i < len(terms):
        term = terms[i]
        value = _plain_digit(term)
        if value is None and term in _WORD_VALUE:
            value = _WORD_VALUE[term]
        if value is not None and i + 1 < len(terms) \
                and terms[i + 1] in _SCALES and value < 1000:
            units.append((i, i + 2, value * _SCALES[terms[i + 1]]))
            i += 2
            continue
        if value is not None:
            units.append((i, i + 1, value))
        elif term in _SCALES:
            units.append((i, i + 1, _SCALES[term]))
        i += 1
    return units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-value rewrites of ``query``, original excluded.

    A grouped literal in the raw query (``1.000``) is first
    collapsed to its plain value so its token pair is one
    unit.  At most ``_MAX_TRANSFORMS`` rewrites, deterministic
    order; ``()`` when no numeric unit has an alternative.
    """
    if re.search(r"\d,\d|\d\.\d{1,2}\b", query):
        return ()  # decimal/version literal: not an integer value
    collapsed = _GROUPED_RE.sub(
        lambda m: m.group(0).replace(".", ""), query)
    terms = _tokens(collapsed)
    units = _units(terms)[:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(_tokens(query))
    options = []
    kept = []
    for start, end, value in units:
        # Identity form kept: the rewritten != original check
        # below drops it, and a grouped literal (1.000) needs
        # its plain form, which equals the collapsed unit.
        alts = list(equivalent_forms(value))
        if len(alts) > 1:
            kept.append((start, end, value))
            options.append(alts)
    units = kept
    if not units:
        return ()
    out: list[str] = []
    for combo in itertools.product(*options):
        pieces, cursor = [], 0
        for (start, end, _value), form in zip(units, combo):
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


def search_numeric_equivalence(index: Any, query: str, *,
                               limit: int = 10,
                               ranking: str = "current",
                               candidates: str = "relaxed"
                               ) -> list[dict[str, Any]]:
    """Baseline search with numeric-equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "numeric_equivalence": False,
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
        # Every transformed token must exist in the vocabulary;
        # otherwise this form cannot AND-match anything.
        report = index.vocabulary_report(rewritten)
        if report["oov_terms"]:
            continue
        for hit in index.search(rewritten, limit=100,
                                ranking=ranking, candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append({**hit, "numeric_equivalence": True,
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
