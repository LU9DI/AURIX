"""Opt-in PT-BR blood-pressure equivalence rescue.

Gap: colloquial ``pressao 12 por 8`` / ``doze por oito`` /
``12x8`` is exactly ``120/80 mmHg``; both value tokens
differ from the clinical presentation, so the AND set
empties against a document written the other way.  A
reading is parsed only with an explicit context token
(pressao/arterial/mmhg/hipertensao/sistolica/diastolica):
bare ``12 por 8`` is a multiplication or a score and is
never touched.  Scale is strict -- both small means
colloquial x10, both large means full mmHg, mixed or
in-between is refused, never guessed or rounded.
Design, guards and frozen synthetic gate:
docs/BLOOD_PRESSURE_EQUIVALENCE.md.  Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({"pressao", "arterial", "mmhg",
                      "hipertensao", "sistolica", "diastolica"})
_WORDS = {
    4: "quatro", 5: "cinco", 6: "seis", 7: "sete", 8: "oito",
    9: "nove", 10: "dez", 11: "onze", 12: "doze", 13: "treze",
    14: "quatorze", 15: "quinze", 16: "dezesseis",
    17: "dezessete", 18: "dezoito", 19: "dezenove",
    20: "vinte", 21: "vinte e um", 22: "vinte e dois",
    23: "vinte e tres", 24: "vinte e quatro",
    25: "vinte e cinco", 26: "vinte e seis",
}
_VALUE_OF = {word: value for value, word in _WORDS.items()}
_WORD_ALT = "|".join(sorted(_VALUE_OF, key=len, reverse=True))
_SEP = r"(?:\s*[/x]\s*|\s+por\s+)"
_UNIT_RE = re.compile(
    r"(?<![\w.,+\-/])"
    rf"(?P<sys>\d+|{_WORD_ALT})"
    rf"{_SEP}"
    rf"(?P<dia>\d+|{_WORD_ALT})"
    r"(?![\w.,]|\s*[/x]\s*\d|\s+por\s+(?:\d|"
    rf"{_WORD_ALT})\b)")
# Chained readings refuse outright (a sub-pair must never be
# rescued out of ``12 por 8 por 6`` / ``120/80/60``).
_CHAIN_RE = re.compile(
    rf"(?:\d+|{_WORD_ALT}){_SEP}(?:\d+|{_WORD_ALT}){_SEP}"
    rf"(?:\d+|{_WORD_ALT})\b")
# Any number-separator-number left after collapsing (decimal,
# chained or second reading) refuses the whole query.
_LEFTOVER_RE = re.compile(
    rf"(?<![\w])\d+(?:[.,]\d+)?{_SEP}\d+"
    rf"|\b(?:{_WORD_ALT})\s+por\s+(?:{_WORD_ALT})\b")


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _value(raw: str) -> int | None:
    if raw in _VALUE_OF:
        return _VALUE_OF[raw]
    if len(raw) > 1 and raw.startswith("0"):
        return None  # leading zero: a code, not a reading
    return int(raw)


def _canonical(match: re.Match) -> tuple[int, int] | None:
    """Exact (systolic, diastolic) mmHg, or None=refuse."""
    sys_raw, dia_raw = match.group("sys"), match.group("dia")
    sys_v, dia_v = _value(sys_raw), _value(dia_raw)
    if sys_v is None or dia_v is None:
        return None
    word_form = sys_raw in _VALUE_OF or dia_raw in _VALUE_OF
    if sys_v <= 30 and dia_v <= 20:
        sys_v, dia_v = sys_v * 10, dia_v * 10  # colloquial
    elif word_form:
        return None  # words only ever name the colloquial scale
    elif not (sys_v >= 50 and dia_v >= 25):
        return None  # mixed / in-between scale: never guess
    if not (50 <= sys_v <= 260 and 25 <= dia_v <= 160):
        return None
    if sys_v <= dia_v:
        return None  # inverted pair is not a reading
    return sys_v, dia_v


def _forms(reading: tuple[int, int]) -> tuple[str, ...]:
    sys_v, dia_v = reading
    out = [f"{sys_v} {dia_v}", f"{sys_v} por {dia_v}",
           f"{sys_v} {dia_v} mmhg"]
    if sys_v % 10 == 0 and dia_v % 10 == 0:
        s, d = sys_v // 10, dia_v // 10
        out.append(f"{s} por {d}")
        if s in _WORDS and d in _WORDS:
            out.append(f"{_WORDS[s]} por {_WORDS[d]}")
    return tuple(dict.fromkeys(out))


def equivalent_forms(reading: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same reading.

    A bare reading without context is accepted here (the
    caller asserts it is a reading); query parsing in
    ``transformed_queries`` enforces the context guard.
    """
    if not isinstance(reading, str):
        return ()
    match = _UNIT_RE.fullmatch(_fold(reading).strip())
    if match is None:
        return ()
    canonical = _canonical(match)
    return _forms(canonical) if canonical is not None else ()


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholder, units) or None=refuse."""
    folded = _fold(query)
    if not _CONTEXT.intersection(_tokens(folded)):
        return None  # no context: multiplication/score/ratio
    if _CHAIN_RE.search(folded):
        return None
    placeholders: dict[str, tuple[int, int]] = {}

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
    if len(placeholders) > 1:
        return None  # one reading per query
    if _LEFTOVER_RE.search(collapsed):
        return None  # decimal/chained/second reading remains
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-reading rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed
    if not units:
        return ()
    original = " ".join(_tokens(query))
    (start, end, reading), = units
    out: list[str] = []
    for form in _forms(reading):
        rewritten = " ".join(
            terms[:start] + [form] + terms[end:])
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
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ("and", "relaxed"):
        raise ValueError("candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError("query must have at most 20 unique terms")
    return terms


def search_blood_pressure_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with blood-pressure rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "blood_pressure_equivalence": False,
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
                    {**hit, "blood_pressure_equivalence": True,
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
