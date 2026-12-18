"""Opt-in PT-BR broadband-speed equivalence rescue.

Gap: ``internet 500 mega`` / ``fibra 1 giga`` and
``500 mbps`` / ``1000 mbps`` name the same declared
retail plan speed with no shared speed token, so the
AND set empties against a listing written the other
way.  A broadband context token is mandatory;
storage/data-allowance contexts are refused (there
mega/giga are bytes).  Closed ladder; off-ladder
values refused, never snapped.  Design, guards and
frozen synthetic gate:
docs/BROADBAND_SPEED_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_LADDER = (50, 100, 150, 200, 250, 300, 350, 400, 450,
           500, 600, 700, 800, 900, 1000, 2000)


def _forms_for(value: int) -> tuple[str, ...]:
    if value < 1000:
        return (f"{value} mega", f"{value} megas",
                f"{value} mbps", f"{value} megabits")
    giga = value // 1000
    return (f"{giga} giga", f"{giga} gigas",
            f"{value} mega", f"{value} megas",
            f"{giga} gbps", f"{value} mbps")


# Mbps value -> generated forms; form -> Mbps value.
_FORMS: dict[int, tuple[str, ...]] = {
    value: _forms_for(value) for value in _LADDER}
_BY_FORM = {form: value for value, forms in _FORMS.items()
            for form in forms}
_CONTEXT = frozenset({
    "internet", "fibra", "banda", "velocidade",
    "download", "upload", "wifi", "plano"})
# Byte quantities / data allowances: refuse outright.
_GUARD_WORDS = frozenset({
    "arquivo", "arquivos", "armazenamento", "memoria",
    "ram", "ssd", "hd", "pendrive", "cartao", "dados",
    "franquia", "movel", "celular", "chip", "byte",
    "bytes", "gigabytes", "megabytes"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int] | None:
    """(terms w/ placeholder span, Mbps value)."""
    folded = _fold(query)
    if re.search(r"\d[.,/]\d|\d\s*-\s*\d", folded):
        return None  # decimal / fraction / range
    tokens = _tokens(folded)
    if _GUARD_WORDS.intersection(tokens):
        return None
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no broadband context: untouched
    hits = []
    for i in range(len(tokens) - 1):
        form = f"{tokens[i]} {tokens[i + 1]}"
        if form in _BY_FORM:
            hits.append((i, _BY_FORM[form]))
    if len(hits) != 1:
        return None  # exactly one speed per query
    i, value = hits[0]
    if not require_context and len(tokens) != 2:
        return None  # bare expression only
    terms = tokens[:i] + ["zx0zx"] + tokens[i + 2:]
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, value


def equivalent_forms(speed: str) -> tuple[str, ...]:
    """Index-token forms of the same broadband speed.

    A bare speed without context is accepted here (the
    caller asserts it is a plan speed); query parsing
    in ``transformed_queries`` enforces the context
    and guard rules.
    """
    if not isinstance(speed, str):
        return ()
    parsed = _parse(speed, require_context=False)
    if parsed is None:
        return ()
    return _FORMS[parsed[1]]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent broadband-speed rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, value = parsed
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


def search_broadband_speed_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with broadband-speed rescue.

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
        {**hit, "broadband_speed_equivalence": False,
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
                     "broadband_speed_equivalence": True,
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
