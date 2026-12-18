"""Opt-in PT-BR month name/number rescue.

Gap: ``relatorio janeiro`` / ``relatorio jan`` and
``relatorio mes 1`` name the same month with no shared
token, so the AND set empties against a text written
the other way. A calendar context token outside the
matched span is mandatory; bare names/abbreviations,
bare ``mes N``, off-table numbers (``mes 13``),
decimals, spelled numbers and place/person senses are
refused, never snapped. One leftover 4-digit year
(1900..2099) is preserved. Closed declared table
(12 rows). Design, guards and frozen synthetic gate:
docs/MONTH_NAME_EQUIVALENCE.md. Default
byte-identical; nothing wired into ContentIndex.search.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: (full name, abbreviation).
# Forms per row: name, abbrev, "mes N", "mes NN".
_TABLE: tuple[tuple[str, str], ...] = (
    ("janeiro", "jan"), ("fevereiro", "fev"),
    ("marco", "mar"), ("abril", "abr"),
    ("maio", "mai"), ("junho", "jun"),
    ("julho", "jul"), ("agosto", "ago"),
    ("setembro", "set"), ("outubro", "out"),
    ("novembro", "nov"), ("dezembro", "dez"),
)
_CONTEXT = frozenset({
    "agenda", "calendario", "competencia", "mes",
    "prazo", "relatorio", "vencimento"})
# Place/person senses: refuse outside the matched span.
_GUARD_WORDS = frozenset({
    "rio", "cidade", "estado", "praia", "oceano",
    "nome", "sobrenome", "pessoa", "antonio"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _forms(row: int) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    name, abbrev = _TABLE[row]
    n = row + 1
    forms = [(name,), (abbrev,), ("mes", str(n)),
             ("mes", f"{n:02d}")]
    return tuple(dict.fromkeys(forms))


def _spans(tokens: list[str]):
    """(start, end, row) month-expression hits.

    Shapes: declared full name, declared abbreviation,
    or ``mes`` + exact month number (padded or not).
    Off-table numbers yield no hit, never snapped.
    """
    hits = []
    for row in range(len(_TABLE)):
        for form in _forms(row):
            size = len(form)
            for i in range(len(tokens) - size + 1):
                if tuple(tokens[i:i + size]) == form:
                    hits.append((i, i + size, row))
    hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    kept = []
    for hit in hits:
        if any(hit[0] < k[1] and k[0] < hit[1]
               for k in kept):
            continue
        kept.append(hit)
    return sorted(kept)


def _is_year(token: str) -> bool:
    return (len(token) == 4 and token.isdigit()
            and 1900 <= int(token) <= 2099)


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int, tuple] | None:
    """(terms w/ placeholder span, row, matched)."""
    tokens = _tokens(query)
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one month per query
    start, end, row = hits[0]
    leftover = tokens[:start] + tokens[end:]
    if require_context and not _CONTEXT.intersection(
            leftover):
        return None  # no calendar context: untouched
    if _GUARD_WORDS.intersection(leftover):
        return None  # place/person sense: refuse
    digits = [t for t in leftover
              if any(c.isdigit() for c in t)]
    if digits and not (len(digits) == 1
                       and _is_year(digits[0])):
        return None  # leftover number (year excepted)
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    return terms, row, tuple(tokens[start:end])


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same month.

    A bare expression without context is accepted here
    (the caller asserts it is a month); parsing in
    ``transformed_queries`` enforces context/guards.
    Off-table numbers return ``()``.
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f) for f in _forms(parsed[1]))


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent month rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, row, matched = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _forms(row):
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


def search_month_name_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with month name/number rescue.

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
        {**hit, "month_name_equivalence": False,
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
                     "month_name_equivalence": True,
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
