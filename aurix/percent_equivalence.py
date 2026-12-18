"""Opt-in PT-BR percent-equivalence rescue over ``ContentIndex``.

Gap: tokenisation drops ``%``, so ``50% desconto`` indexes
as ``50 desconto`` while ``cinquenta por cento desconto``
has no digit token and ``50 por cento desconto`` carries
``por``/``cento`` tokens the symbol form lacks; either
direction can empty the AND set.  Numeric equivalence
covers bare values but has no percent unit, never reads
the raw ``%``, and has no compound number words
(``vinte e cinco`` = 25).  Design, guards and the frozen
synthetic gate: docs/PERCENT_EQUIVALENCE.md.  Opt-in only;
``ContentIndex.search`` and every default are
byte-identical -- this module runs only when asked.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_SYMBOL_RE = re.compile(r"(?<!\d)(\d{1,3})\s*%(?!\d)")
_DECIMAL_RE = re.compile(r"\d[.,]\d")
_MAX_TERMS = 20
_MAX_UNITS = 2
_MAX_TRANSFORMS = 16

_UNITS = {0: "zero", 1: "um", 2: "dois", 3: "tres", 4: "quatro",
          5: "cinco", 6: "seis", 7: "sete", 8: "oito", 9: "nove",
          10: "dez", 11: "onze", 12: "doze", 13: "treze",
          14: "quatorze", 15: "quinze", 16: "dezesseis",
          17: "dezessete", 18: "dezoito", 19: "dezenove"}
_TENS = {20: "vinte", 30: "trinta", 40: "quarenta",
         50: "cinquenta", 60: "sessenta", 70: "setenta",
         80: "oitenta", 90: "noventa", 100: "cem"}
_WORD_VALUE = {w: v for v, w in {**_UNITS, **_TENS}.items()}
_WORD_VALUE["catorze"] = 14
_WORD_VALUE["duas"] = 2


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def word_form(value: int) -> str | None:
    """PT-BR number word(s) for 0..100, else ``None``."""
    if type(value) is not int or not 0 <= value <= 100:
        return None
    if value in _UNITS:
        return _UNITS[value]
    if value in _TENS:
        return _TENS[value]
    return f"{_TENS[value // 10 * 10]} e {_UNITS[value % 10]}"


def equivalent_forms(value: int) -> tuple[str, ...]:
    """Index-token forms of the same integer percentage.

    Pure and deterministic: symbol tokens (``50``, as
    ``50%`` tokenises), digit spelled, and word spelled
    when a word form exists (0..100).
    """
    if type(value) is not int or not 0 <= value <= 999:
        return ()
    forms = {str(value), f"{value} por cento",
             f"{value} porcento"}
    word = word_form(value)
    if word is not None:
        forms.add(f"{word} por cento")
    return tuple(sorted(forms))


def _plain_digit(term: str) -> int | None:
    if not term.isdigit() or len(term) > 3:
        return None
    if len(term) > 1 and term.startswith("0"):
        return None  # code, not a value
    return int(term)


def _units(terms: list[str],
           symbol_at: dict[int, int]) -> list[tuple[int, int, int]]:
    """(start, end, value) percent units in the token list.

    ``symbol_at`` maps a token index to the value of a raw
    ``N%`` literal at that position (the ``%`` itself never
    tokenises, so it must be read from the raw query).
    """
    units: list[tuple[int, int, int]] = []
    i = 0
    while i < len(terms):
        if i in symbol_at:
            units.append((i, i + 1, symbol_at[i]))
            i += 1
            continue
        # Spelled: <number> por cento | <number> porcento,
        # number = digit | word | tens e unit.
        spans: list[tuple[int, int]] = []
        digit = _plain_digit(terms[i])
        if digit is not None:
            spans.append((i + 1, digit))
        if terms[i] in _WORD_VALUE:
            spans.append((i + 1, _WORD_VALUE[terms[i]]))
            if (terms[i] in _TENS.values() and i + 2 < len(terms)
                    and terms[i + 1] == "e"
                    and terms[i + 2] in _WORD_VALUE
                    and 1 <= _WORD_VALUE[terms[i + 2]] <= 9):
                spans.append((i + 3, _WORD_VALUE[terms[i]]
                              + _WORD_VALUE[terms[i + 2]]))
        matched = False
        for end, value in sorted(spans, reverse=True):
            if terms[end:end + 2] == ["por", "cento"]:
                units.append((i, end + 2, value))
                i = end + 2
                matched = True
                break
            if terms[end:end + 1] == ["porcento"]:
                units.append((i, end + 1, value))
                i = end + 1
                matched = True
                break
        if not matched:
            i += 1
    return units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-percent rewrites, original excluded.

    ``()`` for decimal percent, numberless ``por cento``,
    leading-zero codes, or no percent unit.
    """
    if not isinstance(query, str) or _DECIMAL_RE.search(query):
        return ()
    terms = _tokens(query)
    # Locate raw ``N%`` literals by token position: walk the
    # folded query token by token, matching symbol literals
    # in order against their digit token.
    symbol_at: dict[int, int] = {}
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", query)
        if not unicodedata.combining(c)).lower()
    token_spans = [(m.group(0), m.start())
                   for m in _TOKEN_RE.finditer(folded)]
    for match in _SYMBOL_RE.finditer(folded):
        value = _plain_digit(match.group(1))
        if value is None:
            return ()  # leading-zero percent: refuse whole query
        for idx, (term, start) in enumerate(token_spans):
            if start == match.start(1) and term == match.group(1):
                symbol_at[idx] = value
                break
    units = _units(terms, symbol_at)[:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(terms)
    options = [list(equivalent_forms(value))
               for _s, _e, value in units]
    out: list[str] = []
    for combo in itertools.product(*options):
        pieces, cursor = [], 0
        for (start, end, _value), form in zip(units, combo):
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


def search_percent_equivalence(index: Any, query: str, *,
                               limit: int = 10,
                               ranking: str = "current",
                               candidates: str = "relaxed"
                               ) -> list[dict[str, Any]]:
    """Baseline search with percent-equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "percent_equivalence": False,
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
        report = index.vocabulary_report(rewritten)
        if report["oov_terms"]:
            continue
        for hit in index.search(rewritten, limit=100,
                                ranking=ranking, candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append({**hit, "percent_equivalence": True,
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
