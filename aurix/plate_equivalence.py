"""Opt-in PT-BR vehicle plate equivalence rescue.

Gap: legacy ``ABC-1234`` splits to ``abc 1234`` while the
same vehicle in Mercosul format is ``ABC1C34`` (official
conversion: second digit 0-9 -> A-J); no form shares
tokens with the converted form, so either direction can
empty the AND set.  Identifier slice is letters-only code
concatenation; no queued slice reads a plate.  Format
equivalence only; no registry/ownership check.  A native
Mercosul A-J plate is format-identical to a converted
legacy plate, so hits stay annotated and opt-in/shadow.
Design, guards and frozen synthetic gate:
docs/PLATE_EQUIVALENCE.md.  Default byte-identical.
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
_ANCHOR = r"(?:placa\s*[:\-]?\s*)?"
_UNIT_RE = re.compile(
    r"(?<![\w.\-])" + _ANCHOR + r"(?P<letters>[a-z]{3})"
    r"(?:[- ])?(?P<d1>\d)(?P<mid>[0-9a-z])(?P<tail>\d{2})"
    r"(?![\w\-])")
_ATTEMPT_RE = re.compile(r"\b[a-z]{3}[0-9a-z]{4,5}\b")
_CONTEXT_REFUSE_RE = re.compile(
    r"\b(cpf|cnpj|cep|telefone|celular|whatsapp|protocolo"
    r"|pedido|chassi|renavam)\b")
_PLACEHOLDERS = {"abc1234", "abc1c34"}


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _canonical(letters: str, d1: str, mid: str,
               tail: str) -> str | None:
    """Mercosul concat form, or None if placeholder."""
    if mid.isdigit():
        mercosul = f"{letters}{d1}{chr(ord('a') + int(mid))}{tail}"
        legacy = f"{letters}{d1}{mid}{tail}"
    else:
        mercosul = f"{letters}{d1}{mid}{tail}"
        legacy = (f"{letters}{d1}{ord(mid) - ord('a')}{tail}"
                  if mid <= "j" else None)
    if mercosul in _PLACEHOLDERS or legacy in _PLACEHOLDERS:
        return None
    if len(set(letters)) == 1 and len(set(d1 + tail)) == 1:
        return None  # AAA0000-style placeholder
    return mercosul


def equivalent_forms(plate: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same plate."""
    if not isinstance(plate, str):
        return ()
    match = _UNIT_RE.fullmatch(_fold(plate).strip())
    if match is None:
        return ()
    g = match.groupdict()
    mercosul = _canonical(g["letters"], g["d1"], g["mid"],
                          g["tail"])
    if mercosul is None:
        return ()
    letters, rest = mercosul[:3], mercosul[3:]
    forms = {mercosul, f"{letters} {rest}",
             f"placa {mercosul}", f"placa {letters} {rest}"}
    if rest[1] <= "j":  # has a legacy equivalent
        legacy = (f"{letters}{rest[0]}"
                  f"{ord(rest[1]) - ord('a')}{rest[2:]}")
        forms |= {legacy, f"{letters} {legacy[3:]}",
                  f"placa {legacy}",
                  f"placa {letters} {legacy[3:]}"}
    return tuple(sorted(forms))


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    placeholders: dict[str, str] = {}

    def unit(match: re.Match) -> str:
        g = match.groupdict()
        mercosul = _canonical(g["letters"], g["d1"], g["mid"],
                              g["tail"])
        if mercosul is None:
            raise ValueError
        key = f"zx{len(placeholders)}zx"
        placeholders[key] = mercosul
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    if any(any(c.isdigit() for c in m.group())
           for m in _ATTEMPT_RE.finditer(collapsed)):
        return None  # malformed plate-shaped leftover
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-plate rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed[0], parsed[1][:_MAX_UNITS]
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


def search_plate_equivalence(index: Any, query: str, *,
                           limit: int = 10,
                           ranking: str = "current",
                           candidates: str = "relaxed"
                           ) -> list[dict[str, Any]]:
    """Baseline search with plate equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "plate_equivalence": False,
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
                                "plate_equivalence": True,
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
