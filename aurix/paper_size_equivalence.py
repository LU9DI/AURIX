"""Opt-in paper-size equivalence rescue.

Gap: ``papel a4`` and ``papel 210x297 mm`` / ``folha
21x29,7 cm`` name the same sheet with no shared size
token, so the AND set empties against a document written
the other way.  A size is parsed only with an explicit
context token (papel/folha/sulfite/...): bare ``a4`` is a
car model, bare ``carta`` is mail.  Closed exact table
(ISO 216 A0-A10, carta/letter, oficio BR); off-table
dimensions are refused, never snapped to the nearest
size.  Design, guards and frozen synthetic gate:
docs/PAPER_SIZE_EQUIVALENCE.md.  Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({
    "papel", "papeis", "folha", "folhas", "sulfite",
    "impressora", "impressao", "resma"})
_GUARD_WORDS = frozenset({
    "audi", "carro", "automovel", "veiculo", "sedan",
    "correio", "legal"})
# label -> (width_mm, height_mm); carta/letter share a size.
_SIZES = {
    "a0": (841, 1189), "a1": (594, 841), "a2": (420, 594),
    "a3": (297, 420), "a4": (210, 297), "a5": (148, 210),
    "a6": (105, 148), "a7": (74, 105), "a8": (52, 74),
    "a9": (37, 52), "a10": (26, 37),
    "carta": (216, 279), "letter": (216, 279),
    "oficio": (216, 330),
}
_BY_DIMS = {dims: label for label, dims in _SIZES.items()
            if label != "letter"}
_LABEL_RE = re.compile(
    r"(?<![\w.,+\-])(a(?:10|[0-9])|carta|letter|oficio)"
    r"(?![\w.,])")
_DIMS_RE = re.compile(
    r"(?<![\w.,+\-])(\d{1,4})(?:[.,](\d))?\s*(?:x|por)\s*"
    r"(\d{1,4})(?:[.,](\d))?"
    r"(?:\s*(mm|milimetros|cm|centimetros)\b)?"
    r"(?![\w.,])")
_SPACED_RE = re.compile(
    r"(?<![\w.,+\-])(\d{2,4})\s+(\d{2,4})\s+"
    r"(?:mm|milimetros)\b(?![\w.,])")


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _dims_mm(match: re.Match) -> tuple[int, int] | None:
    w_int, w_dec, h_int, h_dec, unit = match.groups()
    for part in (w_int, h_int):
        if len(part) > 1 and part.startswith("0"):
            return None  # leading zero: a code, not a size
    if unit in ("cm", "centimetros"):
        # Exact tenths: 29,7 cm -> 297 mm, never rounded.
        width = int(w_int) * 10 + int(w_dec or 0)
        height = int(h_int) * 10 + int(h_dec or 0)
    elif unit in ("mm", "milimetros"):
        if w_dec or h_dec:
            return None  # decimal mm refused
        width, height = int(w_int), int(h_int)
    else:
        if w_dec or h_dec:
            return None  # bare decimal: unit is mandatory
        width, height = int(w_int), int(h_int)  # bare = mm
    if (width, height) in _BY_DIMS:
        return width, height
    if (height, width) in _BY_DIMS:
        return height, width  # rotated sheet, same size
    return None  # off-table: never snapped


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str] | None:
    """(terms with unit placeholder, canonical label)."""
    folded = _fold(query)
    tokens = _tokens(folded)
    if require_context:
        if not _CONTEXT.intersection(tokens):
            return None  # no context: never touched
        if _GUARD_WORDS.intersection(tokens):
            return None  # car/mail/other-size context
    found: list[tuple[int, int, str]] = []
    for match in _LABEL_RE.finditer(folded):
        found.append((match.start(), match.end(),
                      match.group(1)))
    for match in _DIMS_RE.finditer(folded):
        dims = _dims_mm(match)
        if dims is None:
            return None  # malformed/off-table: refuse all
        found.append((match.start(), match.end(),
                      _BY_DIMS[dims]))
    for match in _SPACED_RE.finditer(folded):
        if any(match.start() < end and start < match.end()
               for start, end, _ in found):
            continue  # already covered by the dims pattern
        w_int, h_int = match.groups()
        if any(len(p) > 1 and p.startswith("0")
               for p in (w_int, h_int)):
            return None
        width, height = int(w_int), int(h_int)
        dims = ((width, height) if (width, height)
                in _BY_DIMS else (height, width))
        if dims not in _BY_DIMS:
            return None
        found.append((match.start(), match.end(),
                      _BY_DIMS[dims]))
    if len(found) != 1:
        return None  # exactly one size unit per query
    start, end, label = found[0]
    if label == "letter":
        label = "carta"
    collapsed = folded[:start] + " zx0zx " + folded[end:]
    terms = _tokens(collapsed)
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, label


def _cm(mm: int, *, spaced: bool) -> str:
    whole, tenth = divmod(mm, 10)
    if tenth == 0:
        return str(whole)
    return f"{whole} {tenth}" if spaced else f"{whole},{tenth}"


def _forms(label: str) -> tuple[str, ...]:
    width, height = _SIZES[label]
    labels = ("carta", "letter") if label == "carta" \
        else (label,)
    forms = [
        *labels,
        f"{width}x{height}",
        f"{height}x{width}",  # rotated sheet
        f"{width}x{height} mm",
        f"{width} {height} mm",
        f"{width} por {height} milimetros",
        f"{_cm(width, spaced=False)}x"
        f"{_cm(height, spaced=False)} cm",
        f"{_cm(width, spaced=True)} "
        f"{_cm(height, spaced=True)} cm",
    ]
    return tuple(dict.fromkeys(forms))


def equivalent_forms(size: str) -> tuple[str, ...]:
    """Index-token forms of the same paper size.

    A bare size without context is accepted here (the
    caller asserts it is a paper size); query parsing in
    ``transformed_queries`` enforces the context guard.
    """
    if not isinstance(size, str):
        return ()
    parsed = _parse(size, require_context=False)
    if parsed is None:
        return ()
    terms, label = parsed
    if terms != ["zx0zx"]:
        return ()
    return _forms(label)


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent paper-size rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, label = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _forms(label):
        rewritten = " ".join(
            terms[:start] + [form] + terms[start + 1:])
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
        raise ValueError(
            "ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ("and", "relaxed"):
        raise ValueError(
            "candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError(
            "query must have at most 20 unique terms")
    return terms


def search_paper_size_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with paper-size rescue. Opt-in.

    Fires only when the AND set is empty; additive and
    capped at floor(limit*3/10) over a relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "paper_size_equivalence": False,
                  "transformed_query": None}
                 for hit in baseline]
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
                                ranking=ranking,
                                candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append(
                    {**hit, "paper_size_equivalence": True,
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
