"""Opt-in mattress-size equivalence rescue.

Gap: ``colchao casal``, ``colchao 138x188`` and
``colchao 1,38x1,88 m`` name the same BR trade size with
no shared token, so the AND set empties against a
document written another way.  A size is parsed only
with an explicit mattress/bed context token; marital,
band and screen contexts are refused.  Closed exact
table (declared BR convention, width x length cm);
off-table, swapped and height-bearing dimensions are
refused, never snapped.  Design, guards and frozen
synthetic gate: docs/MATTRESS_SIZE_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({
    "colchao", "colchoes", "cama", "camas"})
_GUARD_WORDS = frozenset({
    "casamento", "noivos", "estado", "civil",
    "banda", "musica", "show",
    "tela", "tv", "monitor", "resolucao"})
# Leftover unit tokens outside the matched form: refuse
# (``138x188 mm``, ``138x188 cm``, ``casal metros``).
_LEFTOVER_UNITS = frozenset({
    "mm", "cm", "m", "metro", "metros",
    "polegada", "polegadas"})
# name -> (width_cm, length_cm), declared BR convention.
_TABLE = {
    "berco": (70, 130),
    "mini cama": (70, 150),
    "solteiro": (88, 188),
    "solteiro king": (96, 203),
    "viuva": (128, 188),
    "casal": (138, 188),
    "queen": (158, 198),
    "king": (193, 203),
}


def _meters(cm: int) -> str:
    return f"{cm // 100},{cm % 100:02d}"


def _forms(name: str) -> tuple[str, ...]:
    width, length = _TABLE[name]
    return (
        name,
        f"{width}x{length}",
        f"{width} x {length} cm",
        f"{_meters(width)}x{_meters(length)} m",
        f"{_meters(width)} x {_meters(length)} metros",
    )


_FORMS = {name: _forms(name) for name in _TABLE}
_BY_FORM = {form: name for name, forms in _FORMS.items()
            for form in forms}
# Parse-only, never generated: dot-decimal metres and
# the ``queen size`` / ``king size`` aliases.
for _name, (_w, _l) in _TABLE.items():
    _mw = _meters(_w).replace(",", ".")
    _ml = _meters(_l).replace(",", ".")
    _BY_FORM[f"{_mw}x{_ml} m"] = _name
    _BY_FORM[f"{_mw} x {_ml} metros"] = _name
_BY_FORM["queen size"] = "queen"
_BY_FORM["king size"] = "king"
_LABEL_RE = re.compile(
    r"(?<![\w.,+\-#])("
    + "|".join(
        re.escape(form).replace(r"\ ", r"\s+")
        for form in sorted(_BY_FORM, key=len, reverse=True))
    + r")(?![\w.,#])")


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str] | None:
    """(terms with size placeholder, canonical name)."""
    folded = _fold(query)
    tokens = _tokens(folded)
    if require_context:
        if not _CONTEXT.intersection(tokens):
            return None  # no context: never touched
        if _GUARD_WORDS.intersection(tokens):
            return None  # marital / band / screen context
    found = [(match.start(), match.end(),
              _BY_FORM[" ".join(match.group(1).split())])
             for match in _LABEL_RE.finditer(folded)]
    if len(found) != 1:
        return None  # exactly one size unit per query
    start, end, name = found[0]
    collapsed = folded[:start] + " zx0zx " + folded[end:]
    terms = _tokens(collapsed)
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    if _LEFTOVER_UNITS.intersection(terms):
        return None  # stray unit token: refuse outright
    return terms, name


def equivalent_forms(size: str) -> tuple[str, ...]:
    """Index-token forms of the same mattress size.

    A bare size without context is accepted here (the
    caller asserts it is a mattress size); query parsing
    in ``transformed_queries`` enforces the context
    guard.
    """
    if not isinstance(size, str):
        return ()
    parsed = _parse(size, require_context=False)
    if parsed is None:
        return ()
    terms, canonical = parsed
    if terms != ["zx0zx"]:
        return ()
    return _FORMS[canonical]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent mattress-size rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, name = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[name]:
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


def search_mattress_size_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with mattress-size rescue. Opt-in.

    Fires only when the AND set is empty; additive and
    capped at floor(limit*3/10) over a relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "mattress_size_equivalence": False,
                  "transformed_query": None}
                 for hit in baseline]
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
                    {**hit, "mattress_size_equivalence": True,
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
