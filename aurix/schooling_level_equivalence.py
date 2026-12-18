"""Opt-in PT-BR schooling-level equivalence rescue.

Gap: ``segundo grau completo`` and ``ensino medio
completo`` (likewise primeiro/fundamental,
terceiro/superior) name the same schooling level with
no shared level token, so the AND set empties against
a listing written the other way.  An education context
token is mandatory; non-education ``grau`` contexts
(burns, maths, kinship, ...) are refused.  Closed
declared table; off-table levels refused, never
snapped.  Design, guards and frozen synthetic gate:
docs/SCHOOLING_LEVEL_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: level -> index-token forms.
_FORMS: dict[int, tuple[str, ...]] = {
    1: ("primeiro grau", "1o grau", "1 grau",
        "ensino fundamental"),
    2: ("segundo grau", "2o grau", "2 grau",
        "ensino medio"),
    3: ("terceiro grau", "3o grau", "3 grau",
        "ensino superior", "nivel superior"),
}
_BY_FORM = {form: level for level, forms in _FORMS.items()
            for form in forms}
_CONTEXT = frozenset({
    "completo", "completa", "incompleto", "incompleta",
    "cursando", "concluido", "concluida", "escolaridade",
    "formacao", "diploma", "curriculo", "requisito",
    "requisitos", "vaga", "vagas"})
# Non-education "grau" senses: refuse outright.
_GUARD_WORDS = frozenset({
    "queimadura", "queimaduras", "equacao", "funcao",
    "polinomio", "primo", "prima", "parentesco",
    "temperatura", "alcool", "miopia", "lente",
    "oculos", "dioptria", "tribunal", "instancia",
    "crime", "homicidio"})
# Level words that must not survive outside the span.
_LEVEL_WORDS = frozenset({
    "fundamental", "medio", "superior", "grau",
    "primeiro", "segundo", "terceiro", "quarto"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int] | None:
    """(terms w/ placeholder span, level)."""
    tokens = _tokens(query)
    if _GUARD_WORDS.intersection(tokens):
        return None
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no education context: untouched
    hits = []
    for i in range(len(tokens) - 1):
        form = f"{tokens[i]} {tokens[i + 1]}"
        if form in _BY_FORM:
            hits.append((i, _BY_FORM[form]))
    if len(hits) != 1:
        return None  # exactly one level per query
    i, level = hits[0]
    if not require_context and len(tokens) != 2:
        return None  # bare expression only
    terms = tokens[:i] + ["zx0zx"] + tokens[i + 2:]
    rest = [t for t in terms if t != "zx0zx"]
    if _LEVEL_WORDS.intersection(rest):
        return None  # second level / stray level word
    if any(any(c.isdigit() for c in t) for t in rest):
        return None  # leftover number: refuse outright
    return terms, level


def equivalent_forms(level: str) -> tuple[str, ...]:
    """Index-token forms of the same schooling level.

    A bare level without context is accepted here (the
    caller asserts it is schooling); query parsing in
    ``transformed_queries`` enforces the context and
    guard rules.
    """
    if not isinstance(level, str):
        return ()
    parsed = _parse(level, require_context=False)
    if parsed is None:
        return ()
    return _FORMS[parsed[1]]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent schooling-level rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, level = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[level]:
        rewritten = " ".join(
            terms[:start] + [form] + terms[start + 1:])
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


def search_schooling_level_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with schooling-level rescue.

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
        {**hit, "schooling_level_equivalence": False,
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
                     "schooling_level_equivalence": True,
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
