"""Opt-in PT-BR CEP (postal code) equivalence rescue.

Gap: ``01310-100`` splits to ``01310 100``, ``01310100``
is a single token (leading zero significant), and
``cep 01310 100`` shares no token sequence with either;
any direction can empty the AND set.  Identifier slice is
letters-only code concatenation, numeric refuses
leading-zero/long terms, phone refuses ``cep`` context.
Format equivalence only; no existence/ownership check.
Design, guards and frozen synthetic gate:
docs/CEP_EQUIVALENCE.md.  Opt-in only;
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
_ANCHOR = (r"(?:(?P<anchor>cep|codigo\s+postal)"
           r"\s*[:\-]?\s*)?")
_UNIT_RE = re.compile(
    r"(?<![\w.\-])" + _ANCHOR + r"(?:"
    r"(?P<h1>\d{5})-(?P<h2>\d{3})"
    r"|(?P<s1>\d{5}) (?P<s2>\d{3})"
    r"|(?P<bare>\d{8})"
    r")(?![\w\-]|\d)")
_CONTEXT_REFUSE_RE = re.compile(
    r"\b(cpf|cnpj|telefone|celular|whatsapp|protocolo"
    r"|pedido|ddd)\b")


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _valid(digits: str) -> bool:
    return (len(digits) == 8 and digits.isdigit()
            and len(set(digits)) > 1)


def equivalent_forms(digits: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same CEP."""
    if not (isinstance(digits, str) and _valid(digits)):
        return ()
    head, tail = digits[:5], digits[5:]
    return tuple(sorted({
        f"{head} {tail}",
        digits,
        f"cep {head} {tail}",
        f"cep {digits}",
    }))


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    placeholders: dict[str, str] = {}

    def unit(match: re.Match) -> str:
        g = match.groupdict()
        if g["h1"] is not None:
            digits = g["h1"] + g["h2"]
        elif g["anchor"] is None:
            # Bare/spaced digits are date/phone/protocol
            # ambiguous without the cep anchor.
            raise ValueError
        elif g["s1"] is not None:
            digits = g["s1"] + g["s2"]
        else:
            digits = g["bare"]
        if not _valid(digits):
            raise ValueError
        key = f"cepx{len(placeholders)}x"
        placeholders[key] = digits
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    terms = _tokens(collapsed)
    if any(t.isdigit() and len(t) >= 8 for t in terms):
        return None  # unparsed long identifier leftover
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-CEP rewrites, original excluded."""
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


def search_cep_equivalence(index: Any, query: str, *,
                           limit: int = 10,
                           ranking: str = "current",
                           candidates: str = "relaxed"
                           ) -> list[dict[str, Any]]:
    """Baseline search with CEP equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "cep_equivalence": False,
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
                                "cep_equivalence": True,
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
