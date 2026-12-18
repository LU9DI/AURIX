"""Opt-in PT-BR AC capacity BTU/TR/kcal rescue.

Gap: ``ar condicionado 12000 btus`` / ``split 12 mil
btus`` and ``split 1 tr`` / ``split 3024 kcal/h`` name
the same nominal cooling capacity with no shared
value/system token, so the AND set empties against a
text written the other way. An AC context token is
mandatory (``ar`` alone is not context); off-table
sizes, heating/other appliances, bare tonelada
(weight), kW and bare numbers are refused, never
snapped. Closed declared table (12 rows, TR =
BTU/12000, kcal/h = BTU x 0,252). Design, guards and
frozen synthetic gate: docs/AC_CAPACITY_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_ATTACHED_RE = re.compile(r"^(\d+)(btus|btu|kcal|tr)$")
_MAX_TERMS = 20

# Closed declared table: (BTU/h, TR, kcal/h). TR =
# BTU/12000 and kcal/h = BTU*0.252 are exact in every
# row; every value is unique per system, so reverse
# lookup is exact.
_TABLE: tuple[tuple[int, str, int], ...] = (
    (6000, "0.5", 1512), (9000, "0.75", 2268),
    (12000, "1", 3024), (15000, "1.25", 3780),
    (18000, "1.5", 4536), (21000, "1.75", 5292),
    (24000, "2", 6048), (27000, "2.25", 6804),
    (30000, "2.5", 7560), (36000, "3", 9072),
    (48000, "4", 12096), (60000, "5", 15120))
_SYSTEMS = ("btu", "btus", "tr", "kcal", "tonelada",
            "toneladas", "refrigeracao", "mil")
_CONTEXT = frozenset({
    "condicionado", "split", "multisplit", "cassete",
    "vrf"})
# Heating/other senses and systems: refuse when
# present OUTSIDE the matched span.
_GUARD_WORDS = frozenset({
    "aquecedor", "aquecimento", "forno", "fogao",
    "geladeira", "freezer", "churrasqueira", "lareira",
    "piscina", "climatizador", "ventilador", "quente",
    "peso", "carga", "caminhao", "kw", "watts",
    "potencia", "temperatura", "preco", "reais",
    "modelo", "ano", "voltagem", "volts"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _tr_parts(tr: str) -> tuple[str, ...]:
    return tuple(tr.split("."))


def _forms(row: tuple[int, str, int]
           ) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    btu, tr, kcal = row
    mil = str(btu // 1000)
    parts = _tr_parts(tr)
    out: list[tuple[str, ...]] = [
        (str(btu), "btus"), (str(btu), "btu"),
        (f"{btu}btus",), (mil, "mil", "btus"),
        (mil, "000", "btus"),
        parts + ("tr",),
        parts[:-1] + (f"{parts[-1]}tr",),
        parts + ("tonelada", "refrigeracao"),
        parts + ("toneladas", "refrigeracao"),
        parts + ("tonelada", "de", "refrigeracao"),
        (str(kcal), "kcal"), (str(kcal), "kcal", "h"),
        (f"{kcal}kcal",)]
    return tuple(dict.fromkeys(out))


def _lookup() -> dict[tuple[str, str], int]:
    """(system, value) -> table row index."""
    out: dict[tuple[str, str], int] = {}
    for idx, (btu, tr, kcal) in enumerate(_TABLE):
        out[("btu", str(btu))] = idx
        out[("tr", tr)] = idx
        out[("kcal", str(kcal))] = idx
    return out


_LOOKUP = _lookup()


def _norm_tr(whole: str, frac: str | None) -> str:
    if frac is None:
        return whole
    frac = frac.rstrip("0")
    return whole if not frac else f"{whole}.{frac}"


def _spans(tokens: list[str]):
    """(start, end, system, value) capacity hits.

    Shapes: ``12000 btus`` / ``12000btus`` /
    ``12 mil btus`` / ``12 000 btus`` / ``1 tr`` /
    ``1 5 tr`` (tokenizer splits ``1,5``) / ``1 5tr`` /
    ``1 tonelada de refrigeracao`` / ``3024 kcal`` /
    ``3024 kcal h``. No bare-number shape.
    """
    hits = []
    n = len(tokens)
    for i, tok in enumerate(tokens):
        m = _ATTACHED_RE.match(tok)
        if m and not (len(m.group(1)) > 1
                      and m.group(1).startswith("0")):
            system = "btu" if m.group(2).startswith("btu") \
                else m.group(2)
            hits.append((i, i + 1, system, m.group(1)))
        if not tok.isdigit():
            continue
        if len(tok) > 1 and tok.startswith("0"):
            continue  # leading zero: code, not a size
        nxt = tokens[i + 1] if i + 1 < n else ""
        nxt2 = tokens[i + 2] if i + 2 < n else ""
        nxt3 = tokens[i + 3] if i + 3 < n else ""
        if nxt in ("btus", "btu"):
            hits.append((i, i + 2, "btu", tok))
        if nxt == "mil" and nxt2 in ("btus", "btu"):
            hits.append((i, i + 3, "btu",
                         str(int(tok) * 1000)))
        if nxt == "000" and nxt2 in ("btus", "btu"):
            hits.append((i, i + 3, "btu",
                         str(int(tok) * 1000)))
        if nxt == "kcal":
            hits.append((i, i + 2, "kcal", tok))
            if nxt2 == "h":
                hits.append((i, i + 3, "kcal", tok))
        if nxt == "tr":
            hits.append((i, i + 2, "tr", tok))
        # Decimal TR / tonelada: whole frac system.
        if nxt.isdigit() and len(nxt) <= 2:
            value = _norm_tr(tok, nxt)
            if nxt2 == "tr":
                hits.append((i, i + 3, "tr", value))
            if nxt2 in ("tonelada", "toneladas") \
                    and nxt3 == "refrigeracao":
                hits.append((i, i + 4, "tr", value))
            if nxt2 in ("tonelada", "toneladas") \
                    and nxt3 == "de" and i + 4 < n \
                    and tokens[i + 4] == "refrigeracao":
                hits.append((i, i + 5, "tr", value))
        m3 = _ATTACHED_RE.match(nxt) if nxt else None
        if m3 and m3.group(2) == "tr" \
                and len(m3.group(1)) <= 2:
            hits.append((i, i + 2, "tr",
                         _norm_tr(tok, m3.group(1))))
        # Tonelada de refrigeracao, integer TR.
        if nxt in ("tonelada", "toneladas"):
            if nxt2 == "refrigeracao":
                hits.append((i, i + 3, "tr", tok))
            if nxt2 == "de" and nxt3 == "refrigeracao":
                hits.append((i, i + 4, "tr", tok))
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
        return None  # no AC context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one capacity per query
    start, end, system, value = hits[0]
    row_idx = _LOOKUP.get((system, value))
    if row_idx is None:
        return None  # off-table: refused, never snapped
    leftover = tokens[:start] + tokens[end:]
    if _GUARD_WORDS.intersection(leftover):
        return None  # other sense/system: refuse
    if any(t in _SYSTEMS or any(c.isdigit() for c in t)
           for t in leftover):
        return None  # leftover number/system: refuse
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    return terms, row_idx, tuple(tokens[start:end])


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same AC capacity.

    A bare expression without context is accepted here
    (the caller asserts it is AC capacity); parsing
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
    """Equivalent BTU/TR/kcal rewrites, excl. original."""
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


def search_ac_capacity_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with AC-capacity rescue.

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
        {**hit, "ac_capacity_equivalence": False,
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
                     "ac_capacity_equivalence": True,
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
