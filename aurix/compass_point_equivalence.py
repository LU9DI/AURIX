"""Opt-in PT-BR compass-point equivalence rescue.

Gap: ``vento nordeste`` and ``vento NE`` (likewise
norte/N, leste/L, sul/S) name the same compass point
with no shared point token, so the AND set empties
against a text written the other way.  A direction
context token is mandatory; off-table points whose
PT abbreviations collide with function words
(sudeste/se, sudoeste/so, oeste/o, noroeste/no),
16-point and English forms, and region senses are
refused, never snapped.  Closed declared table.
Design, guards and frozen synthetic gate:
docs/COMPASS_POINT_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: point -> index-token forms.
_FORMS: dict[str, tuple[str, ...]] = {
    "norte": ("norte", "n"),
    "nordeste": ("nordeste", "ne"),
    "leste": ("leste", "l"),
    "sul": ("sul", "s"),
}
_BY_FORM = {form: point for point, forms in _FORMS.items()
            for form in forms}
_CONTEXT = frozenset({
    "vento", "ventos", "direcao", "rumo", "bussola",
    "coordenada", "coordenadas", "orientacao",
    "quadrante", "navegacao", "cardeal", "colateral"})
# Off-table points, function-word collisions, English
# and 16-point forms, region senses: refuse outright.
_GUARD_WORDS = frozenset({
    "sudeste", "sudoeste", "oeste", "noroeste",
    "se", "so", "o", "no",
    "nornordeste", "lesnordeste", "lessudeste",
    "susudeste", "susudoeste", "oesudoeste",
    "oesnoroeste", "nornoroeste",
    "nne", "ene", "ese", "sse", "sso", "oso",
    "ono", "nno", "w", "sw", "nw", "west", "east",
    "north", "south", "northeast", "southeast",
    "southwest", "northwest",
    "regiao", "zona", "america", "hemisferio",
    "polo"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str] | None:
    """(terms w/ placeholder span, point)."""
    tokens = _tokens(query)
    if _GUARD_WORDS.intersection(tokens):
        return None
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no direction context: untouched
    hits = [(i, _BY_FORM[t]) for i, t in enumerate(tokens)
            if t in _BY_FORM]
    if len(hits) != 1:
        return None  # exactly one point per query
    i, point = hits[0]
    if not require_context and len(tokens) != 1:
        return None  # bare expression only
    terms = tokens[:i] + ["zx0zx"] + tokens[i + 1:]
    rest = [t for t in terms if t != "zx0zx"]
    if any(any(c.isdigit() for c in t) for t in rest):
        return None  # leftover number: refuse outright
    return terms, point


def equivalent_forms(point: str) -> tuple[str, ...]:
    """Index-token forms of the same compass point.

    A bare point without context is accepted here (the
    caller asserts it is a compass point); query
    parsing in ``transformed_queries`` enforces the
    context and guard rules.
    """
    if not isinstance(point, str):
        return ()
    parsed = _parse(point, require_context=False)
    if parsed is None:
        return ()
    return _FORMS[parsed[1]]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent compass-point rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, point = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[point]:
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


def search_compass_point_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with compass-point rescue.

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
        {**hit, "compass_point_equivalence": False,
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
                     "compass_point_equivalence": True,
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
