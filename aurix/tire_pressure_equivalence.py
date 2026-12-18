"""Opt-in PT-BR tire-pressure psi/libras/bar/kPa rescue.

Gap: ``pneu 32 psi``, ``pneu 32 libras``, ``pneu 2,2
bar`` and ``pneu 221 kpa`` name the same inflation
pressure with no shared value/unit token, so the AND
set empties against a text written the other way. A
tire context token is mandatory; off-ladder values
and other senses (bar = venue, libras = mass/money,
pressao = blood pressure) are refused, never snapped.
Closed declared table (24 psi ladder values, exact
factor, half-up bar/kPa). Design, guards and frozen
synthetic gate: docs/TIRE_PRESSURE_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_ATTACHED_RE = re.compile(r"^(\d+)(psi|bar|kpa|libras)$")
_MAX_TERMS = 20

# Closed declared table: (psi, bar, kpa); bar/kpa are
# the exact-factor values rounded half-up (bar one
# decimal, kPa integer; 1 psi = 6.894757293168 kPa).
# Rounded bar/kPa are unique across the ladder:
# reverse is exact. Libras carries the psi number.
_TABLE: tuple[tuple[int, str, int], ...] = (
    (26, "1.8", 179), (28, "1.9", 193),
    (29, "2.0", 200), (30, "2.1", 207),
    (32, "2.2", 221), (33, "2.3", 228),
    (35, "2.4", 241), (36, "2.5", 248),
    (38, "2.6", 262), (39, "2.7", 269),
    (40, "2.8", 276), (42, "2.9", 290),
    (44, "3.0", 303), (45, "3.1", 310),
    (46, "3.2", 317), (48, "3.3", 331),
    (50, "3.4", 345), (51, "3.5", 352),
    (52, "3.6", 359), (54, "3.7", 372),
    (55, "3.8", 379), (57, "3.9", 393),
    (58, "4.0", 400), (60, "4.1", 414),
)
_UNITS = ("psi", "bar", "kpa", "libras")
_CONTEXT = frozenset({
    "pneu", "pneus", "calibragem", "calibrar"})
# Other senses / different quantity: refuse when
# present OUTSIDE the matched span.
_GUARD_WORDS = frozenset({
    "arterial", "sangue", "hipertensao", "restaurante",
    "cerveja", "bebida", "esterlina", "peso", "carga",
    "torque", "potencia", "temperatura", "velocidade",
    "aro", "sulco", "compressor"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _forms(row: tuple[int, str, int]
           ) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    psi, bar, kpa = row
    whole, frac = bar.split(".")
    out: list[tuple[str, ...]] = [
        (str(psi), "psi"), (f"{psi}psi",),
        (str(psi), "libras"), (f"{psi}libras",),
        (whole, frac, "bar"), (whole, f"{frac}bar"),
        (str(kpa), "kpa"), (f"{kpa}kpa",)]
    if frac == "0":  # declared .0 integer form
        out.append((whole, "bar"))
        out.append((f"{whole}bar",))
    return tuple(out)


def _lookup() -> dict[tuple[str, str], int]:
    """(unit, value) -> table row index."""
    out: dict[tuple[str, str], int] = {}
    for idx, (psi, bar, kpa) in enumerate(_TABLE):
        out[("psi", str(psi))] = idx
        out[("libras", str(psi))] = idx
        out[("bar", bar)] = idx
        if bar.endswith(".0"):
            out[("bar", bar[:-2])] = idx
        out[("kpa", str(kpa))] = idx
    return out


_LOOKUP = _lookup()


def _spans(tokens: list[str]):
    """(start, end, unit, value) pressure-expression hits.

    Shapes: ``32 psi``, ``32psi``, ``2 2 bar`` (the
    tokenizer splits ``2,2``), ``2 2bar``.
    """
    hits = []
    for i, tok in enumerate(tokens):
        m = _ATTACHED_RE.match(tok)
        if m and not (len(m.group(1)) > 1
                      and m.group(1).startswith("0")):
            hits.append((i, i + 1, m.group(2), m.group(1)))
        if not tok.isdigit():
            continue
        if len(tok) > 1 and tok.startswith("0"):
            continue  # leading zero: code, not quantity
        if i + 1 < len(tokens) and tokens[i + 1] in _UNITS:
            hits.append((i, i + 2, tokens[i + 1], tok))
        if i + 2 < len(tokens) and len(tokens[i + 1]) == 1 \
                and tokens[i + 1].isdigit() \
                and tokens[i + 2] in _UNITS:
            hits.append((i, i + 3, tokens[i + 2],
                         f"{tok}.{tokens[i + 1]}"))
        if i + 1 < len(tokens):
            m3 = _ATTACHED_RE.match(tokens[i + 1])
            if m3 and len(m3.group(1)) == 1:
                hits.append((i, i + 2, m3.group(2),
                             f"{tok}.{m3.group(1)}"))
    # Longest span wins where shapes overlap.
    hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    kept = []
    for hit in hits:
        if any(hit[0] < k[1] and k[0] < hit[1]
               for k in kept):
            continue
        kept.append(hit)
    return sorted(kept)


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int, tuple] | None:
    """(terms w/ placeholder span, row idx, matched)."""
    tokens = _tokens(query)
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no tire context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one pressure per query
    start, end, unit, value = hits[0]
    row_idx = _LOOKUP.get((unit, value))
    if row_idx is None:
        return None  # off-ladder: refused, never snapped
    leftover = tokens[:start] + tokens[end:]
    if _GUARD_WORDS.intersection(leftover):
        return None  # other sense/quantity: refuse
    if any(t in _UNITS or any(c.isdigit() for c in t)
           for t in leftover):
        return None  # leftover number/unit: refuse
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    return terms, row_idx, tuple(tokens[start:end])


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same tire pressure.

    A bare expression without context is accepted here
    (the caller asserts it is tire pressure); parsing
    in ``transformed_queries`` enforces context/guards.
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f)
                 for f in _forms(_TABLE[parsed[1]]))


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent psi/libras/bar/kPa rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, row_idx, matched = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _forms(_TABLE[row_idx]):
        if form == matched:
            continue
        rewritten = " ".join(
            terms[:start] + [" ".join(form)]
            + terms[start + 1:])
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


def search_tire_pressure_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with tire-pressure rescue.

    Opt-in.  Fires only when the AND set is empty;
    additive and capped at floor(limit*3/10) over a
    relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [
        {**hit, "tire_pressure_equivalence": False,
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
                                ranking=ranking,
                                candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append(
                    {**hit,
                     "tire_pressure_equivalence": True,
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
