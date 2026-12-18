"""Opt-in PT-BR ISBN-10/ISBN-13 equivalence rescue.

Gap: the same book is ``85-123-4567-X`` (ISBN-10, mod-11
check) and ``978-85-123-4567-8`` (ISBN-13, mod-10 check),
hyphenated, spaced or concatenated; no form shares tokens
with the converted form, so either direction can empty
the AND set.  Identifier slice is letters-only code
concatenation; no queued slice reads an ISBN.  Format
equivalence only: a valid check digit proves the string
is well-formed, never that a book exists.  Design, guards
and frozen synthetic gate: docs/ISBN_EQUIVALENCE.md.
Default byte-identical.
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
_UNIT_RE = re.compile(
    r"(?<![\w.\-])"
    r"(?P<anchor>isbn(?:-1(?P<anchor_len>[03]))?\s*[:\-]?\s*)?"
    r"(?P<body>97[89](?:[- ]?\d){10}"
    r"|\d(?:[- ]?\d){8}[- ]?[\dx])"
    r"(?![\w\-])")
_ATTEMPT_RE = re.compile(r"\d+(?:[- ]\d+){2,}")
_CONTEXT_REFUSE_RE = re.compile(
    r"\b(cpf|cnpj|cep|telefone|celular|whatsapp|placa"
    r"|protocolo|pedido|issn|doi)\b")


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _check13(first12: str) -> str:
    total = sum(int(d) * (1 if i % 2 == 0 else 3)
                for i, d in enumerate(first12))
    return str((10 - total % 10) % 10)


def _check10(first9: str) -> str:
    total = sum((10 - i) * int(d)
                for i, d in enumerate(first9))
    value = (11 - total % 11) % 11
    return "x" if value == 10 else str(value)


def _canonical(match: re.Match) -> str | None:
    """ISBN-13 digits, or None if any guard refuses."""
    body = match.group("body")
    anchor = match.group("anchor")
    compact = re.sub(r"[- ]", "", body)
    if len(compact) == 13:
        if match.group("anchor_len") == "0":
            return None  # isbn-10 anchor, 13-digit unit
        if _check13(compact[:12]) != compact[12]:
            return None
        core, canonical = compact[3:12], compact
    elif len(compact) == 10:
        if match.group("anchor_len") == "3":
            return None  # isbn-13 anchor, 10-digit unit
        if _check10(compact[:9]) != compact[9]:
            return None
        if anchor is None:
            groups = re.split(r"[- ]", body)
            if len(groups) == 1 and compact[9] != "x":
                return None  # bare 10 digits: phone-shaped
            if len(groups) > 1 and (len(groups[0]) > 5
                                    or len(groups[-1]) != 1):
                return None  # not ISBN hyphenation shape
        core = compact[:9]
        first12 = "978" + core
        canonical = first12 + _check13(first12)
    else:
        return None
    if len(set(core)) == 1 or core == "123456789":
        return None  # placeholder core
    return canonical


def _grouped(digits: str, sizes: tuple[int, ...]) -> str:
    parts, cursor = [], 0
    for size in sizes:
        parts.append(digits[cursor:cursor + size])
        cursor += size
    return " ".join(parts)


def _forms(canonical: str) -> tuple[str, ...]:
    forms = {canonical, f"isbn {canonical}"}
    for sizes in ((3, 2, 3, 4, 1), (3, 2, 4, 3, 1)):
        grouped = _grouped(canonical, sizes)
        forms |= {grouped, f"isbn {grouped}"}
    if canonical.startswith("978"):  # 979: no ISBN-10 form
        core = canonical[3:12]
        isbn10 = core + _check10(core)
        forms |= {isbn10, f"isbn {isbn10}"}
        for sizes in ((2, 3, 4, 1), (2, 4, 3, 1)):
            grouped = _grouped(isbn10, sizes)
            forms |= {grouped, f"isbn {grouped}"}
    return tuple(sorted(forms))


def equivalent_forms(isbn: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same ISBN."""
    if not isinstance(isbn, str):
        return ()
    match = _UNIT_RE.fullmatch(_fold(isbn).strip())
    if match is None:
        return ()
    canonical = _canonical(match)
    return _forms(canonical) if canonical else ()


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    placeholders: dict[str, str] = {}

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
    if re.search(r"\bisbn\b", collapsed):
        return None  # anchor without a valid unit
    if re.search(r"\d{10,}", collapsed):
        return None  # malformed long digit leftover
    for attempt in _ATTEMPT_RE.finditer(collapsed):
        if len(re.sub(r"\D", "", attempt.group())) >= 10:
            return None  # malformed digit-group leftover
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-ISBN rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed[0], parsed[1][:_MAX_UNITS]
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


def search_isbn_equivalence(index: Any, query: str, *,
                            limit: int = 10,
                            ranking: str = "current",
                            candidates: str = "relaxed"
                            ) -> list[dict[str, Any]]:
    """Baseline search with ISBN equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "isbn_equivalence": False,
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
                                "isbn_equivalence": True,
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
