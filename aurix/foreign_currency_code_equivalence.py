"""Opt-in PT-BR foreign currency name <-> ISO code rescue.

Gap: ``cotacao dolar americano`` and ``cotacao usd``
(likewise libra esterlina/gbp, iene japones/jpy, ...)
name the same foreign currency with no shared token,
so the AND set empties against a text written the
other way. A finance context token is mandatory; bare
ambiguous names (dolar/peso/libra/franco/coroa/yuan),
BRL pair terms and off-table currencies are refused,
never snapped. Closed declared table (12 currencies).
Design, guards and frozen synthetic gate:
docs/FOREIGN_CURRENCY_CODE_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: unit -> index-token forms.
_FORMS: dict[str, tuple[tuple[str, ...], ...]] = {
    "dolar americano": (("dolar", "americano"), ("usd",)),
    "dolar canadense": (("dolar", "canadense"), ("cad",)),
    "dolar australiano": (
        ("dolar", "australiano"), ("aud",)),
    "euro": (("euro",), ("eur",)),
    "libra esterlina": (("libra", "esterlina"), ("gbp",)),
    "iene japones": (
        ("iene", "japones"), ("iene",), ("jpy",)),
    "franco suico": (("franco", "suico"), ("chf",)),
    "peso argentino": (("peso", "argentino"), ("ars",)),
    "peso mexicano": (("peso", "mexicano"), ("mxn",)),
    "yuan chines": (("yuan", "chines"), ("cny",)),
    "coroa sueca": (("coroa", "sueca"), ("sek",)),
    "coroa dinamarquesa": (
        ("coroa", "dinamarquesa"), ("dkk",)),
}
_CONTEXT = frozenset({
    "cambio", "cotacao", "moeda", "conversao", "forex"})
# Ambiguous bare names, BRL pair terms and weight/
# zodiac/sport senses: refuse when present OUTSIDE the
# matched span (``libra esterlina`` itself is fine).
_GUARD_WORDS = frozenset({
    "dolar", "peso", "libra", "franco", "coroa", "yuan",
    "real", "reais", "brl",
    "balanca", "quilo", "kg", "signo", "horoscopo",
    "eurocopa", "campeonato"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _spans(tokens: list[str]):
    """Non-overlapping (start, end, unit, form) hits.

    Longest form wins where forms overlap (``iene
    japones`` over ``iene``)."""
    raw = []
    for unit, forms in _FORMS.items():
        for form in forms:
            for i in range(len(tokens) - len(form) + 1):
                if tuple(tokens[i:i + len(form)]) == form:
                    raw.append((i, i + len(form),
                                unit, form))
    raw.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    kept = []
    for hit in raw:
        if any(hit[0] < k[1] and k[0] < hit[1]
               for k in kept):
            continue
        kept.append(hit)
    return sorted(kept)


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str, tuple] | None:
    """(terms w/ placeholder span, unit, form)."""
    tokens = _tokens(query)
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no finance context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one currency per query
    start, end, unit, form = hits[0]
    leftover = tokens[:start] + tokens[end:]
    if _GUARD_WORDS.intersection(leftover):
        return None  # ambiguous/BRL/other-sense: refuse
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    rest = [t for t in terms if t != "zx0zx"]
    if any(any(c.isdigit() for c in t) for t in rest):
        return None  # leftover number: refuse outright
    return terms, unit, form


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same foreign currency.

    A bare form without context is accepted here (the
    caller asserts it is the currency); parsing in
    ``transformed_queries`` enforces the context and
    guard rules.
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f) for f in _FORMS[parsed[1]])


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent name/code rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, unit, matched = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[unit]:
        if form == matched:
            continue
        rewritten = " ".join(
            terms[:start] + [" ".join(form)]
            + terms[start + 1:])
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


def search_foreign_currency_code_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with currency name/code rescue.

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
        {**hit, "foreign_currency_code_equivalence": False,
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
                     "foreign_currency_code_equivalence": True,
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
