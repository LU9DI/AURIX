"""Opt-in PT-BR weekday equivalence rescue.

Gap: ``horario segunda feira`` and ``horario seg``
(likewise terca/ter, ..., sabado/sab, domingo/dom)
name the same weekday with no shared weekday token,
so the AND set empties against a text written the
other way.  A schedule context token is mandatory;
ordinal/other senses and ranges are refused, never
snapped.  Closed declared table.
Design, guards and frozen synthetic gate:
docs/WEEKDAY_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: weekday -> index-token forms.
_FORMS: dict[str, tuple[tuple[str, ...], ...]] = {
    "segunda": (("segunda", "feira"), ("segunda",),
                ("seg",)),
    "terca": (("terca", "feira"), ("terca",), ("ter",)),
    "quarta": (("quarta", "feira"), ("quarta",),
               ("qua",)),
    "quinta": (("quinta", "feira"), ("quinta",),
               ("qui",)),
    "sexta": (("sexta", "feira"), ("sexta",), ("sex",)),
    "sabado": (("sabado",), ("sab",)),
    "domingo": (("domingo",), ("dom",)),
}
_CONTEXT = frozenset({
    "horario", "aula", "expediente", "atendimento",
    "funcionamento", "reuniao", "escala", "plantao"})
# Ordinal/other senses, relative days and abbreviation
# collisions: refuse outright, never snap.
_GUARD_WORDS = frozenset({
    "vez", "via", "opcao", "parte", "temporada",
    "edicao", "chance", "pessoa", "mao", "ordem",
    "hoje", "ontem", "amanha", "feriado", "semana",
    "sexo", "sexual", "dominio"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _spans(tokens: list[str]):
    """Non-overlapping (start, end, weekday, form) hits.

    Longest form wins where forms overlap (``segunda
    feira`` over bare ``segunda``)."""
    raw = []
    for weekday, forms in _FORMS.items():
        for form in forms:
            for i in range(len(tokens) - len(form) + 1):
                if tuple(tokens[i:i + len(form)]) == form:
                    raw.append((i, i + len(form),
                                weekday, form))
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
    """(terms w/ placeholder span, weekday, form)."""
    tokens = _tokens(query)
    if _GUARD_WORDS.intersection(tokens):
        return None
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no schedule context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one weekday per query
    start, end, weekday, form = hits[0]
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    rest = [t for t in terms if t != "zx0zx"]
    if "feira" in rest:
        return None  # unconsumed feira: market sense
    if any(any(c.isdigit() for c in t) for t in rest):
        return None  # leftover number: refuse outright
    return terms, weekday, form


def equivalent_forms(weekday: str) -> tuple[str, ...]:
    """Index-token forms of the same weekday.

    A bare form without context is accepted here (the
    caller asserts it is the weekday); query parsing
    in ``transformed_queries`` enforces the context
    and guard rules.
    """
    if not isinstance(weekday, str):
        return ()
    parsed = _parse(weekday, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f) for f in _FORMS[parsed[1]])


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent weekday rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, weekday, matched = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[weekday]:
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


def search_weekday_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with weekday rescue.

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
        {**hit, "weekday_equivalence": False,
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
                     "weekday_equivalence": True,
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
