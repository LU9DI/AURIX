"""Opt-in PT-BR airport-code equivalence rescue.

Gap: ``aeroporto guarulhos`` and ``aeroporto gru``
(likewise congonhas/cgh, galeao/gig, ...) name the same
airport with no shared airport token, so the AND set
empties against a text written the other way.  A travel
context token is mandatory; off-table airports/codes
and city/tourism senses are refused, never snapped.
Closed declared table.
Design, guards and frozen synthetic gate:
docs/AIRPORT_CODE_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: airport -> (name tokens, code).
_FORMS: dict[str, tuple[tuple[str, ...], str]] = {
    "guarulhos": (("guarulhos",), "gru"),
    "congonhas": (("congonhas",), "cgh"),
    "galeao": (("galeao",), "gig"),
    "santos dumont": (("santos", "dumont"), "sdu"),
    "confins": (("confins",), "cnf"),
    "viracopos": (("viracopos",), "vcp"),
    "curitiba": (("curitiba",), "cwb"),
    "florianopolis": (("florianopolis",), "fln"),
}
_CONTEXT = frozenset({
    "aeroporto", "voo", "embarque", "desembarque",
    "terminal", "passagem", "destino", "origem"})
# Off-table airports/codes and city/tourism senses:
# refuse outright, never snap.  Several excluded codes
# collide with ordinary words (for, mao, rec).
_GUARD_WORDS = frozenset({
    "brasilia", "bsb", "fortaleza", "for", "recife",
    "rec", "salvador", "ssa", "manaus", "mao", "belem",
    "bel", "poa", "praia", "turismo", "hotel", "cidade"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _spans(tokens: list[str]):
    """All (start, end, airport, is_code) matches."""
    out = []
    for airport, (name, code) in _FORMS.items():
        for i in range(len(tokens) - len(name) + 1):
            if tuple(tokens[i:i + len(name)]) == name:
                out.append((i, i + len(name), airport, False))
        for i, tok in enumerate(tokens):
            if tok == code:
                out.append((i, i + 1, airport, True))
    return out


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str] | None:
    """(terms w/ placeholder span, airport)."""
    tokens = _tokens(query)
    if _GUARD_WORDS.intersection(tokens):
        return None
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no travel context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one airport per query
    start, end, airport, _ = hits[0]
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    rest = [t for t in terms if t != "zx0zx"]
    if any(any(c.isdigit() for c in t) for t in rest):
        return None  # leftover number: refuse outright
    return terms, airport


def equivalent_forms(airport: str) -> tuple[str, ...]:
    """Index-token forms of the same airport.

    A bare name/code without context is accepted here
    (the caller asserts it is the airport); query
    parsing in ``transformed_queries`` enforces the
    context and guard rules.
    """
    if not isinstance(airport, str):
        return ()
    parsed = _parse(airport, require_context=False)
    if parsed is None:
        return ()
    name, code = _FORMS[parsed[1]]
    return (" ".join(name), code)


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent airport-code rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, airport = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in equivalent_forms(airport):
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


def search_airport_code_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with airport-code rescue.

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
        {**hit, "airport_code_equivalence": False,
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
                     "airport_code_equivalence": True,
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
