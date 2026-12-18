"""Opt-in PT-BR BRL currency-equivalence rescue.

Gap: tokenisation splits on ``$ . ,`` so ``R$ 1.500,00``
indexes as ``r 1 500 00`` while ``1500 reais`` / ``1,5 mil
reais`` share no amount token; either direction can empty
the AND set.  Numeric/percent/fraction/unit slices never
read a money amount.  Design, guards and frozen synthetic
gate: docs/CURRENCY_EQUIVALENCE.md.  Opt-in only;
``ContentIndex.search`` and every default byte-identical.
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
_MAX_TRANSFORMS = 16
_MAX_CENTAVOS = 999_999_999  # R$ 9.999.999,99
_SCALES = {"mil": 1_000, "milhao": 1_000_000,
           "milhoes": 1_000_000}
# amount: grouped/plain integer, optional ,XX decimals
_AMOUNT = r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?"
# R$ amount [scale]  |  amount [scale] (de) reais/real
# amount centavos.  Word boundaries keep codes out.
_UNIT_RE = re.compile(
    r"(?<![\w.,-])(?:"
    r"r\$\s*" + _AMOUNT + r"(?:\s+(milhoes|milhao|mil)\b)?"
    r"|" + _AMOUNT + r"(?:\s+(milhoes|milhao|mil)\b)?"
    r"\s+(?:de\s+)?(reais|real)\b"
    r"|(\d+)\s+(centavos?)\b"
    r")(?![\w.,])", re.IGNORECASE)
_FOREIGN_RE = re.compile(
    r"us\$|(?<!r)\$|€|£|\b(dolares|dolar|euros|euro|"
    r"libras|iene|ienes)\b", re.IGNORECASE)


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _grouped(reais: int) -> str:
    """Thousands-grouped index tokens: 1500 -> '1 500'."""
    s = f"{reais:,}".replace(",", ".")
    return s.replace(".", " ")


def equivalent_forms(centavos: int) -> tuple[str, ...]:
    """Index-token forms of exactly the same BRL amount."""
    if type(centavos) is not int or not 0 < centavos <= _MAX_CENTAVOS:
        return ()
    reais, cent = divmod(centavos, 100)
    forms = {f"r {reais} {cent:02d}", f"{reais} {cent:02d}"}
    if reais >= 1000:
        forms.add(f"r {_grouped(reais)} {cent:02d}")
        forms.add(f"{_grouped(reais)} {cent:02d}")
    if cent == 0:
        word = "real" if reais == 1 else "reais"
        forms.add(f"{reais} {word}")
        forms.add(f"r {reais}")
        if reais >= 1000:
            forms.add(f"{_grouped(reais)} reais")
            forms.add(f"r {_grouped(reais)}")
        for scale_word, scale in (("mil", 1_000),
                                  ("milhoes", 1_000_000)):
            if reais >= scale and reais % scale == 0:
                forms.add(f"{reais // scale} {scale_word} reais")
            elif reais >= scale and (reais * 10) % scale == 0:
                whole, tenth = divmod(reais * 10 // scale, 10)
                forms.add(f"{whole} {tenth} {scale_word} reais")
    if reais == 0:
        forms.add(f"{cent} centavos")
    return tuple(sorted(forms))


def _amount_centavos(int_part: str, dec_part: str | None,
                     scale_word: str | None) -> int | None:
    """Exact centavos or None=refuse (ambiguity/code)."""
    digits = int_part.replace(".", "")
    if len(digits) > 1 and digits.startswith("0"):
        return None  # leading-zero code, not an amount
    scale = _SCALES[scale_word] if scale_word else 1
    if dec_part is None:
        centavos = int(digits) * scale * 100
    elif len(dec_part) == 2 and scale == 1:
        centavos = int(digits) * 100 + int(dec_part)
    elif len(dec_part) == 1 and scale > 1:
        # 1,5 mil reais: exact only if scale*100 divisible
        centavos = (int(digits) * 10 + int(dec_part)) * scale * 10
    else:
        return None  # 1,500 / 1,5 reais / 1,50 mil: ambiguous
    if not 0 < centavos <= _MAX_CENTAVOS:
        return None
    return centavos


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if "%" in folded or _FOREIGN_RE.search(folded):
        return None
    if re.search(r"-\s*(r\$|\d)", folded):
        return None  # negative amount
    placeholders: dict[str, int] = {}

    def unit(match: re.Match) -> str:
        g = match.groups()
        if g[7] is not None:  # centavos branch
            raw = g[7]
            if len(raw) > 1 and raw.startswith("0"):
                raise ValueError
            centavos = int(raw)
            if not 0 < centavos <= _MAX_CENTAVOS:
                raise ValueError
        else:
            # R$ branch groups 0-2, reais branch groups 3-5
            int_part, dec, scale = (g[0], g[1], g[2]) \
                if g[0] is not None else (g[3], g[4], g[5])
            centavos = _amount_centavos(int_part, dec, scale)
            if centavos is None:
                raise ValueError
        key = f"curr{len(placeholders)}x"
        placeholders[key] = centavos
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    if re.search(r"\d[.,]\d|r\$", collapsed):
        return None  # leftover malformed amount literal
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-amount rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed[:1][0], parsed[1][:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(_tokens(query))
    options = [list(equivalent_forms(v)) for _s, _e, v in units]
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


def search_currency_equivalence(index: Any, query: str, *,
                                limit: int = 10,
                                ranking: str = "current",
                                candidates: str = "relaxed"
                                ) -> list[dict[str, Any]]:
    """Baseline search with currency-equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "currency_equivalence": False,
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
                                "currency_equivalence": True,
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
