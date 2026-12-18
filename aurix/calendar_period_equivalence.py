"""Opt-in PT-BR calendar-period equivalence rescue.

Gap: the same duration is ``2 semestres`` / ``12 meses`` /
``1 ano`` / ``um ano``, ``1 trimestre`` / ``3 meses``,
``1 quinzena`` / ``15 dias``, ``1 decada`` / ``10 anos``.
Value and period tokens both differ, so the AND set empties
against a document in another presentation.  The queued
unit-conversion slice covers hora/minuto/segundo/dia/semana
only; mes/ano and the named periods are absent from its
table, and numeric equivalence never rescales.  Two exact
families (months, days) are never converted into each
other -- a month is not a fixed number of days.  A form is
generated only when its value is an exact integer.
Design, guards and frozen synthetic gate:
docs/CALENDAR_PERIOD_EQUIVALENCE.md.  Default byte-identical.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_MAX_UNITS = 2
_MAX_TRANSFORMS = 48
# family -> (canonical cap, unit -> (factor, singular, plural,
# article for value 1))
_FAMILIES: dict[str, tuple[int, dict[str, tuple]]] = {
    "months": (12000, {
        "mes": (1, "mes", "meses", "um"),
        "bimestre": (2, "bimestre", "bimestres", "um"),
        "trimestre": (3, "trimestre", "trimestres", "um"),
        "semestre": (6, "semestre", "semestres", "um"),
        "ano": (12, "ano", "anos", "um"),
        "decada": (120, "decada", "decadas", "uma"),
        "seculo": (1200, "seculo", "seculos", "um"),
    }),
    "days": (3650, {
        "dia": (1, "dia", "dias", "um"),
        "quinzena": (15, "quinzena", "quinzenas", "uma"),
    }),
}
_UNIT_OF: dict[str, tuple[str, str]] = {}
for _family, (_cap, _units) in _FAMILIES.items():
    for _name, (_f, _sing, _plur, _art) in _units.items():
        _UNIT_OF[_sing] = (_family, _name)
        _UNIT_OF[_plur] = (_family, _name)
_WORDS = "|".join(sorted(_UNIT_OF, key=len, reverse=True))
_UNIT_RE = re.compile(
    r"(?<![\w.,+\-])"
    r"(?P<value>\d+|um|uma)\s+"
    rf"(?P<unit>{_WORDS})\b")
_LEFTOVER_RE = re.compile(rf"\b(?:{_WORDS})\b")
_CONTEXT_REFUSE_RE = re.compile(r"\bmenos\b")


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _canonical(match: re.Match) -> tuple[str, int] | None:
    """(family, canonical value) or None if a guard refuses."""
    family, name = _UNIT_OF[match.group("unit")]
    cap, units = _FAMILIES[family]
    factor, _sing, _plur, article = units[name]
    raw = match.group("value")
    if raw in ("um", "uma"):
        if raw != article:
            return None  # gender disagreement: not a duration
        value = 1
    else:
        if len(raw) > 1 and raw.startswith("0"):
            return None  # leading zero: a code
        value = int(raw)
    canonical = value * factor
    if not 1 <= canonical <= cap:
        return None
    return family, canonical


def _forms(unit: tuple[str, int]) -> tuple[str, ...]:
    family, canonical = unit
    _cap, units = _FAMILIES[family]
    out: list[str] = []
    for _name, (factor, sing, plur, _article) in units.items():
        if canonical % factor:
            continue  # not exact in this unit; never round
        value = canonical // factor
        out.append(f"{value} {sing if value == 1 else plur}")
        # No article form generated: "uma quinzena" AND-matches
        # any document with the common article + period word,
        # flooding the capped rescue slots (caught by tests).
        # Article forms are parsed query-side only.
    return tuple(dict.fromkeys(out))


def equivalent_forms(period: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same duration."""
    if not isinstance(period, str):
        return ()
    match = _UNIT_RE.fullmatch(_fold(period).strip())
    if match is None:
        return ()
    unit = _canonical(match)
    return _forms(unit) if unit is not None else ()


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    placeholders: dict[str, tuple[str, int]] = {}

    def unit(match: re.Match) -> str:
        canonical = _canonical(match)
        if canonical is None:
            raise ValueError
        key = f"zx{len(placeholders)}zx"
        placeholders[key] = canonical
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    if _LEFTOVER_RE.search(collapsed):
        return None  # period word not consumed by a valid unit
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    if len(units) > _MAX_UNITS:
        return None
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-period rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed
    if not units:
        return ()
    original = " ".join(_tokens(query))
    options = [list(_forms(v)) for _s, _e, v in units]
    if any(len(alts) < 2 for alts in options):
        return ()
    out: list[str] = []
    for combo in itertools.product(*options):
        pieces, cursor = [], 0
        for (start, end, _v), form in zip(units, combo):
            pieces.extend(terms[cursor:start])
            pieces.append(form)
            cursor = end
        pieces.extend(terms[cursor:])
        rewritten = " ".join(pieces)
        if rewritten != original and rewritten not in out:
            out.append(rewritten)
        if len(out) >= _MAX_TRANSFORMS:
            break
    return tuple(out)


def _validate(query: Any, limit: int, ranking: str,
              candidates: str) -> list[str]:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ("and", "relaxed"):
        raise ValueError("candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError("query must have at most 20 unique terms")
    return terms


def search_calendar_period_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with calendar-period rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "calendar_period_equivalence": False,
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
                                ranking=ranking, candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append(
                    {**hit, "calendar_period_equivalence": True,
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
    base_iter, fresh_iter = iter(untouched), iter(fresh[:budget])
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
