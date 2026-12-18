"""Opt-in temperature equivalence rescue (°C/°F/K).

Gap: the same temperature is ``25 °C`` / ``25 graus
celsius`` / ``77 °F`` / ``298,15 kelvin`` (PT-BR decimal
comma), signed as ``-13 °F`` or ``menos 13 graus
fahrenheit``.  Value and scale tokens both differ across
scales, so the AND set empties against a document in
another scale.  The queued unit-conversion slice covers
length/mass/volume/time and explicitly excludes
Fahrenheit; numeric equivalence never rescales.  Conversion
here is exact affine arithmetic (F = C*9/5 + 32,
K = C + 273.15) with ``Fraction``; a form is generated
only when exact with at most 2 decimal digits, never
rounded.  Negative values generate only sign-preserving
``menos`` forms plus the positive kelvin form, because
index tokens drop ``-`` and a bare form would match the
positive temperature.  Design, guards and frozen synthetic
gate: docs/TEMPERATURE_EQUIVALENCE.md.  Default
byte-identical.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from fractions import Fraction
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_MAX_UNITS = 2
_MAX_TRANSFORMS = 48
_ABSOLUTE_ZERO_C = Fraction(-5463, 20)  # -273.15
_MAX_C = Fraction(10000)
_UNIT_RE = re.compile(
    r"(?<![\w.,+\-])"
    r"(?P<sign>-|\+|menos\s+)?\s*"
    r"(?P<value>\d+(?:[.,]\d{1,2})?)"
    r"(?:\s*(?P<scale>°\s*[cf]|graus\s+(?:celsius|fahrenheit)"
    r"|celsius|fahrenheit|kelvin|k)\b"
    r"|(?P<attached>[cf])\b)")
_CONTEXT_REFUSE_RE = re.compile(
    r"\b(angulo|inclinacao|latitude|longitude|alcool|teor"
    r"|rotacao)\b")
_LEFTOVER_RE = re.compile(
    r"°|\b(celsius|fahrenheit|kelvin|graus)\b")


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _canonical(match: re.Match) -> Fraction | None:
    """Exact Celsius value, or None if any guard refuses."""
    raw = match.group("value")
    int_part, _, dec_part = raw.replace(",", ".").partition(".")
    if len(int_part) > 1 and int_part.startswith("0"):
        return None  # leading zero: a code, not a temperature
    value = Fraction(int(int_part))
    if dec_part:
        value += Fraction(int(dec_part), 10 ** len(dec_part))
    sign = (match.group("sign") or "").strip()
    if sign in ("-", "menos"):
        if value == 0:
            return None  # -0 is not a temperature reading
        value = -value
    scale = match.group("scale") or match.group("attached")
    scale = re.sub(r"[\s°]", "", scale)
    scale = scale.removeprefix("graus")
    if scale == "k" and not dec_part:
        return None  # bare integer k: mil ambiguity
    if scale in ("c", "celsius"):
        celsius = value
    elif scale in ("f", "fahrenheit"):
        celsius = (value - 32) * Fraction(5, 9)
    elif scale in ("k", "kelvin"):
        celsius = value - Fraction(5463, 20)
    else:  # pragma: no cover - regex restricts scale
        return None
    if not _ABSOLUTE_ZERO_C <= celsius <= _MAX_C:
        return None
    return celsius


def _value_tokens(value: Fraction) -> str | None:
    """Index tokens of |value|, or None if not exact <=2dp."""
    hundredths = abs(value) * 100
    if hundredths.denominator != 1:
        return None  # would need rounding; never generate
    whole, frac = divmod(hundredths.numerator, 100)
    if not frac:
        return str(whole)
    spelled = f"{whole} {frac:02d}"
    return spelled.rstrip("0") if frac % 10 == 0 else spelled


def _forms(celsius: Fraction) -> tuple[str, ...]:
    values = {
        "c": celsius,
        "f": celsius * Fraction(9, 5) + 32,
        "k": celsius + Fraction(5463, 20),
    }
    words = {"c": "celsius", "f": "fahrenheit", "k": "kelvin"}
    primary: list[str] = []
    variants: list[str] = []
    for scale in ("c", "f", "k"):
        value = values[scale]
        tokens = _value_tokens(value)
        if tokens is None:
            continue
        # Trailing-zero decimal variant (36,50 vs 36,5).
        spellings = [tokens]
        if " " in tokens and len(tokens.split()[1]) == 1:
            spellings.append(tokens + "0")
        for rank, spelled in enumerate(spellings):
            bucket = primary if rank == 0 else variants
            if value < 0:
                bucket.append(f"menos {spelled} {scale}")
                bucket.append(f"menos {spelled} {words[scale]}")
                bucket.append(
                    f"menos {spelled} graus {words[scale]}")
            else:
                bucket.append(f"{spelled} {scale}")
                bucket.append(f"{spelled} {words[scale]}")
                if scale != "k":  # no "graus kelvin"
                    bucket.append(
                        f"{spelled} graus {words[scale]}")
    return tuple(dict.fromkeys(primary + variants))


def equivalent_forms(temperature: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same temperature."""
    if not isinstance(temperature, str):
        return ()
    match = _UNIT_RE.fullmatch(_fold(temperature).strip())
    if match is None:
        return ()
    celsius = _canonical(match)
    return _forms(celsius) if celsius is not None else ()


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    placeholders: dict[str, Fraction] = {}

    def unit(match: re.Match) -> str:
        celsius = _canonical(match)
        if celsius is None:
            raise ValueError
        key = f"zx{len(placeholders)}zx"
        placeholders[key] = celsius
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    if _LEFTOVER_RE.search(collapsed):
        return None  # scale/graus not consumed by a valid unit
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    if len(units) > _MAX_UNITS:
        return None
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-temperature rewrites, original excluded."""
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


def search_temperature_equivalence(index: Any, query: str, *,
                                   limit: int = 10,
                                   ranking: str = "current",
                                   candidates: str = "relaxed"
                                   ) -> list[dict[str, Any]]:
    """Baseline search with temperature rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "temperature_equivalence": False,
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
                rescued.append({**hit,
                                "temperature_equivalence": True,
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
