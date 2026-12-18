"""Opt-in PT-BR fraction-equivalence rescue over ``ContentIndex``.

Gap: tokenisation splits on ``/`` and ``,``, so ``1/2
desconto`` indexes as ``1 2 desconto`` and ``0,5 desconto``
as ``0 5 desconto``, while ``metade desconto`` / ``tres
quartos desconto`` carry no digit token; either direction
can empty the AND set and the relaxed fallback ranks by
the context term alone.  Numeric equivalence is integer
values (decimals refused), percent equivalence explicitly
refuses ``metade``/``0,5``, unit conversion is physical
units, ordinal is ``1o``/``primeiro`` -- none reads a
proper fraction.  Design, guards and the frozen synthetic
gate: docs/FRACTION_EQUIVALENCE.md.  Opt-in only;
``ContentIndex.search`` and every default are
byte-identical -- this module runs only when asked.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from fractions import Fraction
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_SYMBOL_RE = re.compile(r"(?<!\d)(\d+)/(\d+)(?!\d)")
_DECIMAL_RE = re.compile(r"(?<!\d)(\d+),(\d+)(?!\d)")
_MAX_TERMS = 20
_MAX_UNITS = 2
_MAX_TRANSFORMS = 16
_MAX_DENOMINATOR = 10

_NUMERATORS = {1: "um", 2: "dois", 3: "tres", 4: "quatro",
               5: "cinco", 6: "seis", 7: "sete", 8: "oito",
               9: "nove"}
_NUMERATOR_VALUE = {w: v for v, w in _NUMERATORS.items()}
_NUMERATOR_VALUE["duas"] = 2
# denominator -> (singular, plural), accent-folded tokens
_DENOMINATORS = {3: ("terco", "tercos"),
                 4: ("quarto", "quartos"),
                 5: ("quinto", "quintos"),
                 6: ("sexto", "sextos"),
                 7: ("setimo", "setimos"),
                 8: ("oitavo", "oitavos"),
                 9: ("nono", "nonos"),
                 10: ("decimo", "decimos")}
_DENOMINATOR_VALUE = {w: d for d, pair in _DENOMINATORS.items()
                      for w in pair}
# Exact decimals (<= 2 places) as index tokens, by value.
_DECIMALS = {Fraction(1, 10): ("0 1", "0 10"),
             Fraction(1, 5): ("0 2", "0 20"),
             Fraction(1, 4): ("0 25",),
             Fraction(3, 10): ("0 3", "0 30"),
             Fraction(2, 5): ("0 4", "0 40"),
             Fraction(1, 2): ("0 5", "0 50"),
             Fraction(3, 5): ("0 6", "0 60"),
             Fraction(7, 10): ("0 7", "0 70"),
             Fraction(3, 4): ("0 75",),
             Fraction(4, 5): ("0 8", "0 80"),
             Fraction(9, 10): ("0 9", "0 90")}
_DECIMAL_VALUE = {form: value for value, forms in _DECIMALS.items()
                  for form in forms}


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _word_form(numerator: int, denominator: int) -> str | None:
    if (numerator, denominator) == (1, 2):
        return "metade"
    pair = _DENOMINATORS.get(denominator)
    word = _NUMERATORS.get(numerator)
    if pair is None or word is None:
        return None
    return f"{word} {pair[0] if numerator == 1 else pair[1]}"


def equivalent_forms(value: Fraction) -> tuple[str, ...]:
    """Index-token forms of the same proper fraction.

    Pure and deterministic; every form denotes exactly the
    same rational value: symbol tokens (reduced and
    unreduced, denominator <= 10), PT-BR word forms, digit
    numerator forms, and exact decimals when they exist.
    """
    if not isinstance(value, Fraction) or not 0 < value < 1:
        return ()
    if value.denominator > _MAX_DENOMINATOR:
        return ()
    forms: set[str] = set()
    multiple = 1
    while value.denominator * multiple <= _MAX_DENOMINATOR:
        n = value.numerator * multiple
        d = value.denominator * multiple
        forms.add(f"{n} {d}")
        word = _word_form(n, d)
        if word is not None:
            forms.add(word)
        if d in _DENOMINATORS:
            pair = _DENOMINATORS[d]
            forms.add(f"{n} {pair[0] if n == 1 else pair[1]}")
        multiple += 1
    forms.update(_DECIMALS.get(value, ()))
    return tuple(sorted(forms))


def _valid(numerator: int, denominator: int) -> Fraction | None:
    if not 0 < numerator < denominator <= _MAX_DENOMINATOR:
        return None
    return Fraction(numerator, denominator)


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with fraction placeholders, units) or None=refuse.

    A unit is (start, end, Fraction) over the term list;
    symbol/decimal literals collapse to one placeholder
    term so their token pair is a single unit.  Any
    guarded literal (improper, leading-zero, percent,
    non-exact decimal) refuses the whole query.
    """
    if "%" in query:
        return None  # percent equivalence is another slice
    placeholders: dict[str, Fraction] = {}

    def stash(value: Fraction) -> str:
        key = f"frac{len(placeholders)}x"
        placeholders[key] = value
        return f" {key} "

    def symbol(match: re.Match) -> str:
        raw_n, raw_d = match.group(1), match.group(2)
        if (len(raw_n) > 1 and raw_n.startswith("0")) or (
                len(raw_d) > 1 and raw_d.startswith("0")):
            raise ValueError
        value = _valid(int(raw_n), int(raw_d))
        if value is None:
            raise ValueError
        return stash(value)

    def decimal(match: re.Match) -> str:
        raw_whole, raw_part = match.group(1), match.group(2)
        if raw_whole != "0" or len(raw_part) > 2:
            raise ValueError
        value = _DECIMAL_VALUE.get(
            f"0 {int(raw_part)}" if len(raw_part) == 1
            else f"0 {raw_part}")
        if value is None:
            raise ValueError  # no exact table value: 0,33 etc.
        return stash(value)

    try:
        collapsed = _SYMBOL_RE.sub(symbol, query)
        collapsed = _DECIMAL_RE.sub(decimal, collapsed)
    except ValueError:
        return None
    if re.search(r"\d[./]\d", collapsed):
        return None  # leftover date/version/decimal literal
    terms = _tokens(collapsed)
    if "meio" in terms:
        return None  # ambiguous: meio ambiente, meio-dia
    units: list[tuple[int, int, Fraction]] = []
    i = 0
    while i < len(terms):
        term = terms[i]
        if term in placeholders:
            units.append((i, i + 1, placeholders[term]))
            i += 1
            continue
        if term == "metade":
            units.append((i, i + 1, Fraction(1, 2)))
            i += 1
            continue
        numerator = _NUMERATOR_VALUE.get(term)
        if numerator is None and term.isdigit() \
                and not (len(term) > 1 and term.startswith("0")):
            numerator = int(term)
        if numerator is not None and i + 1 < len(terms) \
                and terms[i + 1] in _DENOMINATOR_VALUE:
            value = _valid(numerator,
                           _DENOMINATOR_VALUE[terms[i + 1]])
            if value is None:
                return None
            units.append((i, i + 2, value))
            i += 2
            continue
        i += 1
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-fraction rewrites of ``query``, original out.

    At most ``_MAX_TRANSFORMS`` rewrites, deterministic
    order; ``()`` when no fraction unit or a guard refuses.
    """
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed
    units = units[:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(_tokens(query))
    options = [list(equivalent_forms(value))
               for _s, _e, value in units]
    if any(len(alts) < 2 for alts in options):
        return ()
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


def search_fraction_equivalence(index: Any, query: str, *,
                                limit: int = 10,
                                ranking: str = "current",
                                candidates: str = "relaxed"
                                ) -> list[dict[str, Any]]:
    """Baseline search with fraction-equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "fraction_equivalence": False,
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
                rescued.append({**hit, "fraction_equivalence": True,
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
