"""Opt-in PT-BR clothing-size equivalence rescue.

Gap: ``blusa m`` and ``blusa 40`` name the same declared
conventional BR women's size with no shared size token,
so the AND set empties against a listing written the
other way.  A size is parsed only immediately after a
whitelisted garment noun (optionally via ``tamanho``/
``tam``); footwear, men's, kids', plus-size and maternity
contexts are refused (different tables).  Closed exact
table; off-table values refused, never snapped.  Design,
guards and frozen synthetic gate:
docs/CLOTHING_SIZE_EQUIVALENCE.md.  Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
# numeric size -> generated forms (letter, numeric).
_FORMS: dict[int, tuple[str, ...]] = {
    36: ("pp", "36"), 38: ("p", "38"), 40: ("m", "40"),
    42: ("g", "42"), 44: ("gg", "44"), 46: ("xg", "46"),
    48: ("xgg", "48"),
}
_BY_FORM = {form: value for value, forms in _FORMS.items()
            for form in forms}
_GARMENTS = frozenset({
    "blusa", "blusas", "saia", "saias", "vestido",
    "vestidos", "calca", "calcas", "short", "shorts",
    "legging", "leggings", "bermuda", "bermudas",
    "macacao", "macacoes"})
# Different size tables / meanings: refuse outright.
_GUARD_WORDS = frozenset({
    "tenis", "sapato", "sapatos", "sandalia", "sandalias",
    "calcado", "calcados", "bota", "botas", "chinelo",
    "chinelos", "sapatilha", "sapatilhas", "masculino",
    "masculina", "homem", "homens", "infantil", "crianca",
    "criancas", "bebe", "bebes", "plus", "gestante",
    "gestantes"})
_SIZE_MARKERS = frozenset({"tamanho", "tam"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_garment: bool
           ) -> tuple[list[str], int, bool] | None:
    """(terms w/ placeholder, numeric size, had_marker)."""
    folded = _fold(query)
    if re.search(r"\d[.,/]\d|\d\s*-\s*\d", folded):
        return None  # decimal / fraction / range
    tokens = _tokens(folded)
    if _GUARD_WORDS.intersection(tokens):
        return None
    hits = []
    for i, tok in enumerate(tokens):
        if tok not in _BY_FORM:
            continue
        marker = i > 0 and tokens[i - 1] in _SIZE_MARKERS
        garment_at = i - 2 if marker else i - 1
        if require_garment:
            if garment_at < 0 or tokens[garment_at] not in (
                    _GARMENTS):
                continue  # size without garment: untouched
        hits.append((i, _BY_FORM[tok], marker))
    if len(hits) != 1:
        return None  # exactly one size per query
    i, value, marker = hits[0]
    if not require_garment and len(tokens) != 1:
        return None  # bare expression only
    terms = tokens[:i] + ["zx0zx"] + tokens[i + 1:]
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, value, marker


def equivalent_forms(size: str) -> tuple[str, ...]:
    """Index-token forms of the same clothing size.

    A bare size without a garment is accepted here (the
    caller asserts it is a clothing size); query parsing
    in ``transformed_queries`` enforces the garment and
    context guards.
    """
    if not isinstance(size, str):
        return ()
    parsed = _parse(size, require_garment=False)
    if parsed is None:
        return ()
    return _FORMS[parsed[1]]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent clothing-size rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_garment=True)
    if parsed is None:
        return ()
    terms, value, _marker = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[value]:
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


def search_clothing_size_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with clothing-size rescue.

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
        {**hit, "clothing_size_equivalence": False,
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
                     "clothing_size_equivalence": True,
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
