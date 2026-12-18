"""Opt-in wire-gauge (AWG) equivalence rescue.

Gap: ``fio 12 awg`` and ``cabo 3,31 mm2`` / ``fio 2,05 mm``
name the same conductor with no shared size token, so the
AND set empties against a document written the other way.
A gauge is parsed only with an explicit context token
(fio/cabo/bitola/condutor); other-gauge contexts (needle,
shotgun, sheet metal) are refused.  Closed exact nominal
table AWG 4..23; off-table/commercial metric sizes are
refused, never snapped.  Design, guards and frozen
synthetic gate: docs/WIRE_GAUGE_EQUIVALENCE.md.  Default
byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({
    "fio", "fios", "cabo", "cabos", "bitola",
    "condutor", "condutores"})
_GUARD_WORDS = frozenset({
    "agulha", "espingarda", "calibre", "chapa",
    "piercing", "unha", "cateter"})
# AWG -> (nominal area mm2 PT-BR, nominal diameter mm).
_TABLE = {
    4: ("21,2", "5,19"), 5: ("16,8", "4,62"),
    6: ("13,3", "4,12"), 7: ("10,5", "3,66"),
    8: ("8,37", "3,26"), 9: ("6,63", "2,91"),
    10: ("5,26", "2,59"), 11: ("4,17", "2,30"),
    12: ("3,31", "2,05"), 13: ("2,62", "1,83"),
    14: ("2,08", "1,63"), 15: ("1,65", "1,45"),
    16: ("1,31", "1,29"), 17: ("1,04", "1,15"),
    18: ("0,823", "1,02"), 19: ("0,653", "0,91"),
    20: ("0,518", "0,81"), 21: ("0,41", "0,72"),
    22: ("0,326", "0,64"), 23: ("0,258", "0,57"),
}


def _forms(n: int) -> tuple[str, ...]:
    area, diameter = _TABLE[n]
    return (f"{n} awg", f"awg {n}", f"{area} mm2",
            f"{area} milimetros quadrados",
            f"{diameter} mm")


_FORMS = {n: _forms(n) for n in _TABLE}
_BY_FORM = {form: n for n, forms in _FORMS.items()
            for form in forms}
# Dot-decimal spellings: parse-only, never generated.
for _n, (_area, _dia) in _TABLE.items():
    _BY_FORM[f"{_area.replace(',', '.')} mm2"] = _n
    _BY_FORM[f"{_area.replace(',', '.')} "
             "milimetros quadrados"] = _n
    _BY_FORM[f"{_dia.replace(',', '.')} mm"] = _n
_LABEL_RE = re.compile(
    r"(?<![\w.,+\-])("
    + "|".join(
        re.escape(form).replace(r"\ ", r"\s+")
        for form in sorted(_BY_FORM, key=len, reverse=True))
    + r")(?![\w.,])")


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int] | None:
    """(terms with gauge placeholder, canonical AWG)."""
    folded = _fold(query)
    tokens = _tokens(folded)
    if require_context:
        if not _CONTEXT.intersection(tokens):
            return None  # no context: never touched
        if _GUARD_WORDS.intersection(tokens):
            return None  # needle/shotgun/sheet gauge
    found = [(match.start(), match.end(),
              _BY_FORM[" ".join(match.group(1).split())])
             for match in _LABEL_RE.finditer(folded)]
    if len(found) != 1:
        return None  # exactly one gauge unit per query
    start, end, gauge = found[0]
    collapsed = folded[:start] + " zx0zx " + folded[end:]
    terms = _tokens(collapsed)
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, gauge


def equivalent_forms(gauge: str) -> tuple[str, ...]:
    """Index-token forms of the same wire gauge.

    A bare gauge without context is accepted here (the
    caller asserts it is a wire gauge); query parsing in
    ``transformed_queries`` enforces the context guard.
    """
    if not isinstance(gauge, str):
        return ()
    parsed = _parse(gauge, require_context=False)
    if parsed is None:
        return ()
    terms, canonical = parsed
    if terms != ["zx0zx"]:
        return ()
    return _FORMS[canonical]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent wire-gauge rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, gauge = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[gauge]:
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


def search_wire_gauge_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with wire-gauge rescue. Opt-in.

    Fires only when the AND set is empty; additive and
    capped at floor(limit*3/10) over a relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "wire_gauge_equivalence": False,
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
                    {**hit, "wire_gauge_equivalence": True,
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
