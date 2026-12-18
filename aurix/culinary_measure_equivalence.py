"""Opt-in culinary-measure equivalence rescue.

Gap: ``colher de sopa de acucar`` and ``15 ml de acucar``
name the same declared conventional volume with no shared
token, so the AND set empties against a document written
the other way.  A measure is parsed only when immediately
followed by an optional ``de`` plus an ingredient noun;
the numeric ``ml`` form additionally requires a known
food noun or a culinary context token.  Closed exact
table; off-table values are refused, never snapped.
Design, guards and frozen synthetic gate:
docs/CULINARY_MEASURE_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
# ml value -> generated forms (word forms, then ml form).
_FORMS: dict[int, tuple[str, ...]] = {
    5: ("colher de cha", "uma colher de cha", "5 ml"),
    10: ("colher de sobremesa", "uma colher de sobremesa",
         "duas colheres de cha", "10 ml"),
    15: ("colher de sopa", "uma colher de sopa",
         "tres colheres de cha", "15 ml"),
    30: ("duas colheres de sopa", "30 ml"),
    45: ("tres colheres de sopa", "45 ml"),
    60: ("quatro colheres de sopa", "60 ml"),
    120: ("meia xicara", "120 ml"),
    240: ("xicara", "uma xicara", "240 ml"),
    480: ("duas xicaras", "480 ml"),
}
_BY_FORM = {form: value for value, forms in _FORMS.items()
            for form in forms}
# Parse-only, never generated: numeric multiplier landing
# on a table value (``2 colheres de cha``, ``2 xicaras``),
# spelled unit and attached form (``15 mililitros``,
# ``15ml``).
for _sing, _plur, _base in (
        ("colher de cha", "colheres de cha", 5),
        ("colher de sobremesa", "colheres de sobremesa", 10),
        ("colher de sopa", "colheres de sopa", 15),
        ("xicara", "xicaras", 240)):
    for _mult in range(1, 7):
        if _mult * _base in _FORMS:
            _BY_FORM[f"{_mult} "
                     f"{_sing if _mult == 1 else _plur}"] = (
                         _mult * _base)
for _value in _FORMS:
    _BY_FORM[f"{_value} mililitros"] = _value
    _BY_FORM[f"{_value}ml"] = _value
_LABEL_RE = re.compile(
    r"(?<![\w.,+\-#/])("
    + "|".join(
        re.escape(form).replace(r"\ ", r"\s+")
        for form in sorted(_BY_FORM, key=len, reverse=True))
    + r")(?![\w.,#/])")
# Medicine / non-food / cutlery context: a spoon dose or a
# utensil is not a recipe volume equivalence.
_GUARD_WORDS = frozenset({
    "remedio", "remedios", "xarope", "dose", "doses",
    "medicamento", "medicamentos", "perfume", "shampoo",
    "detergente", "tinta", "talher", "talheres", "garfo",
    "faca"})
# Serving nouns: ``xicara de cha`` is a drink, not a
# measure of an ingredient.
_GUARD_NOUNS = frozenset({"cha", "cafe", "sopa", "caldo"})
# Foods/ingredients that license the numeric ml form
# without an explicit culinary context token.
_FOOD_NOUNS = frozenset({
    "acucar", "farinha", "leite", "oleo", "manteiga",
    "mel", "aveia", "azeite", "vinagre", "agua", "sal",
    "fermento", "chocolate", "cacau", "amido", "arroz",
    "margarina", "creme", "iogurte", "queijo", "canela",
    "baunilha", "limao", "laranja", "tomate", "cebola",
    "alho", "pimenta", "noz", "castanha", "amendoim",
    "coco", "fuba", "polvilho", "tapioca", "gelatina"})
_CONTEXT_WORDS = frozenset({
    "receita", "receitas", "ingrediente", "ingredientes",
    "preparo", "culinaria"})
_STOP_NOUNS = frozenset({
    "de", "que", "a", "o", "e", "em", "para", "com",
    "sem", "um", "uma", "ao", "aos", "do", "da", "dos",
    "das", "no", "na", "por", "se", "mais", "menos",
    "meia", "meio", "cheia", "cheio", "rasa", "raso"})
# A quantifier directly before the matched form that is
# not part of it (``meia colher de sopa``) means the real
# quantity is something else: refuse, no snap.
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
    """(terms w/ placeholder, ml, had_de, was_numeric)."""
    folded = _fold(query)
    tokens = _tokens(folded)
    if _GUARD_WORDS.intersection(tokens):
        return None  # medicine/non-food/cutlery context
    found = [(m.start(), m.end(),
              _BY_FORM[" ".join(m.group(1).split())],
              m.group(1))
             for m in _LABEL_RE.finditer(folded)]
    if len(found) != 1:
        return None  # exactly one measure per query
    start, end, value, matched = found[0]
    was_numeric = matched.strip()[0].isdigit()
    before = _tokens(folded[:start])
    if before and before[-1] in _PRE_QUANTIFIERS:
        return None
    after = _tokens(folded[end:])
    had_de = bool(after and after[0] == "de")
    if had_de:
        after = after[1:]
    if require_noun:
        if not after:
            return None  # no following noun: untouched
        noun = after[0]
        if (not noun.isalpha() or noun in _STOP_NOUNS
                or noun in _GUARD_NOUNS
                or noun in _GUARD_WORDS):
            return None
        if was_numeric and noun not in _FOOD_NOUNS and not (
                _CONTEXT_WORDS.intersection(tokens)):
            return None  # bare ml is not a spoon measure
    elif before or after:
        return None  # bare expression only
    terms = before + ["zx0zx"] + after
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, value, had_de, was_numeric


def equivalent_forms(measure: str) -> tuple[str, ...]:
    """Index-token forms of the same culinary measure.

    A bare measure without an ingredient is accepted here
    (the caller asserts it is a recipe volume); query
    parsing in ``transformed_queries`` enforces the noun
    and food/context guards.
    """
    if not isinstance(measure, str):
        return ()
    parsed = _parse(measure, require_noun=False)
    if parsed is None:
        return ()
    return _FORMS[parsed[1]]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent culinary-measure rewrites, excl. original."""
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
        if form.endswith(" ml"):
            replacement = form.split()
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


def search_culinary_measure_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with culinary-measure rescue.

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
        {**hit, "culinary_measure_equivalence": False,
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
                     "culinary_measure_equivalence": True,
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
