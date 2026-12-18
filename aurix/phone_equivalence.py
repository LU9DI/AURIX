"""Opt-in PT-BR phone-number equivalence rescue.

Gap: ``(11) 98765-4321`` splits to ``11 98765 4321``,
``11987654321`` / ``5511987654321`` are single tokens, and
``+55 11 9 8765 4321`` shares no token sequence with either;
any direction can empty the AND set.  Identifier slice is
letters-only code concatenation, numeric refuses >9-digit
terms, date/clock/currency never read a phone number.
Design, guards and frozen synthetic gate:
docs/PHONE_EQUIVALENCE.md.  Opt-in only;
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
# Assigned Brazilian area codes (DDDs), exact set.
_VALID_DDD = frozenset(
    list(range(11, 20)) + [21, 22, 24, 27, 28]
    + list(range(31, 36)) + [37, 38] + list(range(41, 50))
    + [51, 53, 54, 55] + list(range(61, 70))
    + [71, 73, 74, 75, 77, 79] + list(range(81, 90))
    + list(range(91, 100)))
_ANCHOR = (r"(?:(?P<anchor>telefone|celular|whatsapp|fone"
           r"|contato|ddd)\s*[:\-]?\s*)?")
_SUB = (r"(?:\d[- ]\d{4}[- ]\d{4}|\d{4,5}[- ]\d{4}"
        r"|\d{8,9})")
_UNIT_RE = re.compile(
    r"(?<![\w.+\-])" + _ANCHOR + r"(?:"
    r"\+55[\s.\-]?(?:\((?P<d1>\d{2})\)|(?P<d1b>\d{2}))"
    r"[\s.\-]?(?P<s1>" + _SUB + r")"
    r"|55(?P<d2>\d{2})(?P<s2>\d{8,9})"
    r"|55[\s.\-](?:\((?P<d3>\d{2})\)|(?P<d3b>\d{2}))"
    r"[\s.\-](?P<s3>" + _SUB + r")"
    r"|\((?P<d4>\d{2})\)\s*(?P<s4>" + _SUB + r")"
    r"|(?P<d5>\d{2})[\s.\-](?P<s5>" + _SUB + r")"
    r"|(?P<bare>\d{10,11})"
    r")(?![\w\-]|\d)")
_CONTEXT_REFUSE_RE = re.compile(
    r"\b(cpf|cnpj|cep|protocolo|pedido|ramal|extensao)\b")


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _valid(ddd: str, sub: str) -> bool:
    if int(ddd) not in _VALID_DDD:
        return False
    if len(sub) == 9:
        return sub.startswith("9")
    if len(sub) == 8:
        return sub[0] in "2345"
    return False


def equivalent_forms(ddd: str, sub: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same phone number."""
    if not (isinstance(ddd, str) and isinstance(sub, str)
            and ddd.isdigit() and sub.isdigit()
            and _valid(ddd, sub)):
        return ()
    head, tail = sub[:-4], sub[-4:]
    forms = {
        f"{ddd} {head} {tail}",
        f"{ddd} {sub}",
        f"{ddd}{sub}",
        f"55 {ddd} {head} {tail}",
        f"55 {ddd}{sub}",
        f"55{ddd}{sub}",
    }
    if len(sub) == 9:
        forms.add(f"{ddd} 9 {sub[1:5]} {tail}")
    return tuple(sorted(forms))


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    if re.search(r"\+\d", folded) and not re.search(
            r"\+55(?![\d])", folded):
        return None  # foreign country code
    if re.search(r"\b0[38]00\b", folded):
        return None  # service number, not a subscriber line
    placeholders: dict[str, tuple[str, str]] = {}

    def unit(match: re.Match) -> str:
        g = match.groupdict()
        if g["bare"] is not None:
            if g["anchor"] is None:
                raise ValueError  # CPF-ambiguous bare digits
            ddd, sub = g["bare"][:2], g["bare"][2:]
        else:
            ddd = next(g[k] for k in
                       ("d1", "d1b", "d2", "d3", "d3b", "d4", "d5")
                       if g[k] is not None)
            raw = next(g[k] for k in
                       ("s1", "s2", "s3", "s4", "s5")
                       if g[k] is not None)
            sub = re.sub(r"\D", "", raw)
        if not _valid(ddd, sub):
            raise ValueError
        key = f"phone{len(placeholders)}x"
        placeholders[key] = (ddd, sub)
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    terms = _tokens(collapsed)
    if any(t.isdigit() and len(t) >= 10 for t in terms):
        return None  # unparsed long identifier leftover
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-number rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed[0], parsed[1][:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(_tokens(query))
    options = [list(equivalent_forms(*v)) for _s, _e, v in units]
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


def search_phone_equivalence(index: Any, query: str, *,
                             limit: int = 10,
                             ranking: str = "current",
                             candidates: str = "relaxed"
                             ) -> list[dict[str, Any]]:
    """Baseline search with phone-number rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "phone_equivalence": False,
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
                                "phone_equivalence": True,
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
