"""Opt-in screen-resolution equivalence rescue.

Gap: ``monitor 1080p``, ``monitor full hd`` and
``monitor 1920x1080`` name exactly the same resolution
with no shared token, so the AND set empties against a
document written another way.  A resolution is parsed
only with an explicit context token (tela/monitor/tv/
resolucao/...): bare ``4k`` is a price or a run and bare
``hd`` is a hard drive, never touched.  Only the exact
16:9 consumer ladder is equated; ambiguous marketing
labels (``2k``, ``wqhd``, ``480p``) and off-table pairs
are refused, never guessed.  Design, guards and frozen
synthetic gate: docs/SCREEN_RESOLUTION_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({
    "tela", "monitor", "tv", "televisao", "resolucao",
    "video", "display", "painel", "notebook", "celular",
    "projetor", "camera"})
# (label height, width, names) -- exact table only.
_TABLE = (
    (144, 256, ()),
    (240, 426, ()),
    (360, 640, ()),
    (720, 1280, ("hd",)),
    (1080, 1920, ("full hd", "fullhd", "fhd")),
    (1440, 2560, ("qhd", "quad hd")),
    (2160, 3840, ("uhd", "ultra hd", "4k")),
    (4320, 7680, ("8k",)),
)
_BY_DIMS = {(w, h): (h, w, names) for h, w, names in _TABLE}
_BY_LABEL = {h: (h, w, names) for h, w, names in _TABLE}
_BY_NAME = {name: (h, w, names)
            for h, w, names in _TABLE for name in names}
_NAME_ALT = "|".join(sorted(_BY_NAME, key=len, reverse=True))
_SEP = r"(?:\s*x\s*|\s+por\s+)"
_UNIT_RE = re.compile(
    r"(?<![\w.,+\-/])"
    rf"(?:(?P<w>\d+){_SEP}(?P<h>\d+)"
    rf"|(?P<label>\d+)p"
    rf"|(?P<name>{_NAME_ALT}))"
    r"(?![\w.,]|\s*x\s*\d|\s+por\s+\d)")
# Chained dimensions refuse outright (a sub-pair must never
# be rescued out of ``1920x1080x60``).
_CHAIN_RE = re.compile(rf"\d+{_SEP}\d+{_SEP}\d+\b")
# Any number-separator-number left after collapsing
# (decimal, chained or second resolution) refuses.
_LEFTOVER_RE = re.compile(
    rf"(?<![\w])\d+(?:[.,]\d+)?{_SEP}\d+"
    rf"|\b\d+p\b|\b(?:{_NAME_ALT})\b")


def _fold(text: str) -> str:
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()
    return folded.replace("×", "x")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _plain(raw: str) -> int | None:
    if len(raw) > 1 and raw.startswith("0"):
        return None  # leading zero: a code, not a dimension
    return int(raw)


def _canonical(match: re.Match) -> tuple | None:
    """Exact table row, or None=refuse."""
    if match.group("name") is not None:
        return _BY_NAME[match.group("name")]
    if match.group("label") is not None:
        height = _plain(match.group("label"))
        return _BY_LABEL.get(height) if height else None
    width, height = _plain(match.group("w")), _plain(
        match.group("h"))
    if width is None or height is None:
        return None
    return _BY_DIMS.get((width, height))


def _forms(row: tuple) -> tuple[str, ...]:
    height, width, names = row
    out = [f"{width}x{height}", f"{width} {height}",
           f"{height}p", *names]
    return tuple(dict.fromkeys(out))


def equivalent_forms(resolution: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same resolution.

    A bare resolution without context is accepted here
    (the caller asserts it is a resolution); query parsing
    in ``transformed_queries`` enforces the context guard.
    """
    if not isinstance(resolution, str):
        return ()
    match = _UNIT_RE.fullmatch(_fold(resolution).strip())
    if match is None:
        return ()
    row = _canonical(match)
    return _forms(row) if row is not None else ()


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholder, units) or None=refuse."""
    folded = _fold(query)
    if not _CONTEXT.intersection(_tokens(folded)):
        return None  # no context: price/run/hard drive
    if _CHAIN_RE.search(folded):
        return None
    placeholders: dict[str, tuple] = {}

    def unit(match: re.Match) -> str:
        row = _canonical(match)
        if row is None:
            raise ValueError
        key = f"zx{len(placeholders)}zx"
        placeholders[key] = row
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    if len(placeholders) > 1:
        return None  # one resolution per query
    if _LEFTOVER_RE.search(collapsed):
        return None  # decimal/chained/second resolution left
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-resolution rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed
    if not units:
        return ()
    original = " ".join(_tokens(query))
    (start, end, row), = units
    out: list[str] = []
    for form in _forms(row):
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


def search_screen_resolution_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with resolution rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "screen_resolution_equivalence": False,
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
                    {**hit, "screen_resolution_equivalence": True,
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
