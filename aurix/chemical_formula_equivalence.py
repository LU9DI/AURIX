"""Opt-in PT-BR chemical-formula equivalence rescue.

Gap: ``formula da agua`` and ``formula h2o`` (likewise
dioxido de carbono/co2, metano/ch4, ...) name the same
compound with no shared compound token, so the AND set
empties against a text written the other way.  A
chemistry context token is mandatory; element senses,
off-table compounds/formulas and everyday senses are
refused, never snapped.  Closed declared table.
Design, guards and frozen synthetic gate:
docs/CHEMICAL_FORMULA_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: compound -> (name tokens, formula).
_FORMS: dict[str, tuple[tuple[str, ...], str]] = {
    "agua": (("agua",), "h2o"),
    "dioxido de carbono": (("dioxido", "de", "carbono"), "co2"),
    "oxigenio": (("oxigenio",), "o2"),
    "hidrogenio": (("hidrogenio",), "h2"),
    "metano": (("metano",), "ch4"),
    "amonia": (("amonia",), "nh3"),
    "cloreto de sodio": (("cloreto", "de", "sodio"), "nacl"),
    "acido sulfurico": (("acido", "sulfurico"), "h2so4"),
}
_CONTEXT = frozenset({
    "quimica", "quimico", "formula", "composto",
    "molecula", "reacao", "substancia", "laboratorio"})
# Element senses, off-table compounds/formulas and
# everyday senses: refuse outright, never snap.
_GUARD_WORDS = frozenset({
    "elemento", "simbolo", "periodica", "atomico",
    "ozonio", "glicose", "etanol", "monoxido",
    "o3", "c6h12o6", "c2h6o", "co", "h2o2", "hcl",
    "naoh", "hno3", "caco3", "beber", "potavel", "sal"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _spans(tokens: list[str]):
    """All (start, end, compound, is_formula) matches."""
    out = []
    for compound, (name, formula) in _FORMS.items():
        for i in range(len(tokens) - len(name) + 1):
            if tuple(tokens[i:i + len(name)]) == name:
                out.append((i, i + len(name), compound, False))
        for i, tok in enumerate(tokens):
            if tok == formula:
                out.append((i, i + 1, compound, True))
    return out


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str] | None:
    """(terms w/ placeholder span, compound)."""
    tokens = _tokens(query)
    if _GUARD_WORDS.intersection(tokens):
        return None
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no chemistry context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one compound per query
    start, end, compound, _ = hits[0]
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    rest = [t for t in terms if t != "zx0zx"]
    if any(any(c.isdigit() for c in t) for t in rest):
        return None  # leftover number: refuse outright
    return terms, compound


def equivalent_forms(compound: str) -> tuple[str, ...]:
    """Index-token forms of the same compound.

    A bare name/formula without context is accepted here
    (the caller asserts it is the compound); query
    parsing in ``transformed_queries`` enforces the
    context and guard rules.
    """
    if not isinstance(compound, str):
        return ()
    parsed = _parse(compound, require_context=False)
    if parsed is None:
        return ()
    name, formula = _FORMS[parsed[1]]
    return (" ".join(name), formula)


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent chemical-formula rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, compound = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in equivalent_forms(compound):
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


def search_chemical_formula_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with chemical-formula rescue.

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
        {**hit, "chemical_formula_equivalence": False,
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
                     "chemical_formula_equivalence": True,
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
