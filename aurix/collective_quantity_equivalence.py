"""Opt-in collective-quantity equivalence rescue.

Gap: ``duzia de ovos`` and ``12 ovos`` name the same
countable quantity with no shared token, so the AND set
empties against a document written the other way.  A
quantity is parsed only when immediately followed by an
optional ``de`` plus a content noun; time/money/measure
nouns and place-value context are refused.  Closed exact
table; off-table values are refused, never snapped.
Design, guards and frozen synthetic gate:
docs/COLLECTIVE_QUANTITY_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
# value -> generated forms (word forms, then numeral).
_FORMS: dict[int, tuple[str, ...]] = {
    6: ("meia duzia", "6"),
    10: ("dezena", "uma dezena", "10"),
    12: ("duzia", "uma duzia", "12"),
    20: ("duas dezenas", "20"),
    24: ("duas duzias", "24"),
    30: ("tres dezenas", "30"),
    36: ("tres duzias", "36"),
    40: ("quatro dezenas", "40"),
    48: ("quatro duzias", "48"),
    50: ("meia centena", "cinco dezenas", "50"),
    60: ("cinco duzias", "seis dezenas", "60"),
    100: ("centena", "uma centena", "100"),
    200: ("duas centenas", "200"),
    300: ("tres centenas", "300"),
}
_BY_FORM = {form: value for value, forms in _FORMS.items()
            for form in forms}
# Parse-only, never generated: numeric multiplier landing
# on a table value (``2 duzias``, ``1 duzia``).
for _unit, _base in (("duzia", 12), ("dezena", 10),
                     ("centena", 100)):
    for _mult in range(1, 7):
        if _mult * _base in _FORMS:
            _BY_FORM[f"{_mult} {_unit}"
                     f"{'s' if _mult > 1 else ''}"] = (
                         _mult * _base)
_LABEL_RE = re.compile(
    r"(?<![\w.,+\-#/])("
    + "|".join(
        re.escape(form).replace(r"\ ", r"\s+")
        for form in sorted(_BY_FORM, key=len, reverse=True))
    + r")(?![\w.,#/])")
# Time / money / measure nouns and place-value context:
# a quantity over these is not a countable-goods count.
_GUARD_WORDS = frozenset({
    "dia", "dias", "mes", "meses", "ano", "anos",
    "hora", "horas", "minuto", "minutos", "segundo",
    "segundos", "semana", "semanas", "real", "reais",
    "dolar", "dolares", "euro", "euros", "kg", "g",
    "mg", "litro", "litros", "ml", "metro", "metros",
    "cm", "mm", "km", "grau", "graus", "porcento",
    "casa", "unidade", "unidades", "posicional",
    "ordem", "aniversario", "idade"})
_STOP_NOUNS = frozenset({
    "de", "que", "a", "o", "e", "em", "para", "com",
    "sem", "um", "uma", "ao", "aos", "do", "da", "dos",
    "das", "no", "na", "por", "se", "mais", "menos",
    "meia", "meio"})
# A quantifier directly before the matched form that is
# not part of it (``meia dezena``, ``duas duzia``) means
# the real quantity is something else: refuse, no snap.
_PRE_QUANTIFIERS = frozenset({
    "meia", "meio", "um", "uma", "dois", "duas", "tres",
    "quatro", "cinco", "seis", "sete", "oito", "nove",
    "dez"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_noun: bool
           ) -> tuple[list[str], int, bool, bool] | None:
    """(terms w/ placeholder, value, had_de, was_numeric)."""
    folded = _fold(query)
    tokens = _tokens(folded)
    if _GUARD_WORDS.intersection(tokens):
        return None  # time/money/measure/place-value
    found = [(m.start(), m.end(),
              _BY_FORM[" ".join(m.group(1).split())],
              m.group(1))
             for m in _LABEL_RE.finditer(folded)]
    if len(found) != 1:
        return None  # exactly one quantity per query
    start, end, value, matched = found[0]
    was_numeric = matched.strip().isdigit()
    before = _tokens(folded[:start])
    if before and before[-1] in _PRE_QUANTIFIERS:
        return None
    after = _tokens(folded[end:])
    had_de = bool(after and after[0] == "de")
    if had_de:
        if was_numeric:
            return None  # ``12 de ovos`` is not a count form
        after = after[1:]
    if require_noun:
        if not after:
            return None  # no following noun: untouched
        noun = after[0]
        if (not noun.isalpha() or noun in _STOP_NOUNS
                or noun in _GUARD_WORDS):
            return None
    elif before or after:
        return None  # bare expression only
    terms = before + ["zx0zx"] + after
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, value, had_de, was_numeric


def equivalent_forms(quantity: str) -> tuple[str, ...]:
    """Index-token forms of the same collective quantity.

    A bare quantity without a noun is accepted here (the
    caller asserts it is a count); query parsing in
    ``transformed_queries`` enforces the noun guard.
    """
    if not isinstance(quantity, str):
        return ()
    parsed = _parse(quantity, require_noun=False)
    if parsed is None:
        return ()
    return _FORMS[parsed[1]]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent collective-quantity rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_noun=True)
    if parsed is None:
        return ()
    terms, value, had_de, was_numeric = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[value]:
        if form.isdigit():
            replacement = [form]
        elif had_de or was_numeric:
            replacement = form.split() + ["de"]
        else:
            replacement = form.split()
        rewritten = " ".join(
            terms[:start] + replacement + terms[start + 1:])
        if rewritten != original and rewritten not in out:
            out.append(rewritten)
    return tuple(out)


def _validate(query: Any, limit: int, ranking: str,
              candidates: str) -> list[str]:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError(
            "ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ("and", "relaxed"):
        raise ValueError(
            "candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError(
            "query must have at most 20 unique terms")
    return terms


def search_collective_quantity_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with collective-quantity rescue.

    Opt-in.  Fires only when the AND set is empty;
    additive and capped at floor(limit*3/10) over a
    relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [
        {**hit, "collective_quantity_equivalence": False,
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
        if index.vocabulary_report(rewritten)["oov_terms"]:
            continue
        for hit in index.search(rewritten, limit=100,
                                ranking=ranking,
                                candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append(
                    {**hit,
                     "collective_quantity_equivalence": True,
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
