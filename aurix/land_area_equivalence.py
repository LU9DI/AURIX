"""Opt-in PT-BR land-area alqueire/hectare rescue.

Gap: ``fazenda 10 alqueires paulista`` and ``fazenda
24,2 hectares`` / ``24,2 ha`` name the same land area
with no shared value/system token, so the AND set
empties against a text written the other way. A
rural-land context token and the regional qualifier
(paulista/mineiro) are mandatory; bare alqueire
(regionally ambiguous, 2x apart), other qualifiers,
colliding hectare values in reverse, off-table areas
and other area systems are refused, never snapped.
Closed declared table (24 rows, 1 alqueire paulista =
2,42 ha, 1 mineiro = 4,84 ha, exact). Design, guards
and frozen synthetic gate:
docs/LAND_AREA_EQUIVALENCE.md. Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_ATTACHED_ALQ_RE = re.compile(r"^(\d+)(alqueires|alqueire)$")
_ATTACHED_HA_RE = re.compile(r"^(\d+)(hectares|hectare|ha)$")
_MAX_TERMS = 20

# Closed declared table: (qualifier, alqueires, hectares
# as decimal string); hectares = alqueires x 2.42
# (paulista) / x 4.84 (mineiro), exact in every row.
_TABLE: tuple[tuple[str, int, str], ...] = (
    ("paulista", 1, "2.42"), ("paulista", 2, "4.84"),
    ("paulista", 3, "7.26"), ("paulista", 4, "9.68"),
    ("paulista", 5, "12.1"), ("paulista", 10, "24.2"),
    ("paulista", 15, "36.3"), ("paulista", 20, "48.4"),
    ("paulista", 25, "60.5"), ("paulista", 30, "72.6"),
    ("paulista", 50, "121"), ("paulista", 100, "242"),
    ("mineiro", 1, "4.84"), ("mineiro", 2, "9.68"),
    ("mineiro", 3, "14.52"), ("mineiro", 4, "19.36"),
    ("mineiro", 5, "24.2"), ("mineiro", 10, "48.4"),
    ("mineiro", 15, "72.6"), ("mineiro", 20, "96.8"),
    ("mineiro", 25, "121"), ("mineiro", 30, "145.2"),
    ("mineiro", 50, "242"), ("mineiro", 100, "484"))
_QUALIFIERS = ("paulista", "mineiro")
_SYSTEMS = ("alqueire", "alqueires", "hectare",
            "hectares", "ha", "paulista", "mineiro")
_CONTEXT = frozenset({
    "fazenda", "sitio", "chacara", "terra", "terras",
    "propriedade", "rural", "imovel"})
# Other systems/qualifiers/senses: refuse when present
# OUTSIDE the matched span.
_GUARD_WORDS = frozenset({
    "acre", "acres", "tarefa", "tarefas", "metro",
    "metros", "m2", "goiano", "baiano", "nortista",
    "preco", "reais", "aluguel"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _ha_forms(hectares: str) -> list[tuple[str, ...]]:
    """Index-token forms of one hectare value."""
    if "." not in hectares:  # integer hectares
        return [(hectares, "hectares"),
                (hectares, "hectare"),
                (hectares, "ha"), (f"{hectares}ha",)]
    whole, frac = hectares.split(".")
    out: list[tuple[str, ...]] = [
        (whole, frac, "hectares"),
        (whole, frac, "hectare"),
        (whole, frac, "ha"), (whole, f"{frac}ha")]
    if len(frac) == 1:  # declared 12,10 spelling of 12,1
        out += [(whole, frac + "0", "hectares"),
                (whole, frac + "0", "ha"),
                (whole, f"{frac}0ha")]
    return out


def _forms(row: tuple[str, int, str]
           ) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    qualifier, alqueires, hectares = row
    out: list[tuple[str, ...]] = [
        (str(alqueires), "alqueires", qualifier),
        (str(alqueires), "alqueire", qualifier),
        (f"{alqueires}alqueires", qualifier)]
    out += _ha_forms(hectares)
    return tuple(dict.fromkeys(out))


def _lookup() -> dict[tuple[str, str], int]:
    """(system, value) -> table row index.

    Hectare values reachable from both qualifiers are
    ambiguous in reverse and deliberately absent.
    """
    out: dict[tuple[str, str], int] = {}
    ha_rows: dict[str, list[int]] = {}
    for idx, (qualifier, alqueires, hectares) in \
            enumerate(_TABLE):
        out[(qualifier, str(alqueires))] = idx
        ha_rows.setdefault(hectares, []).append(idx)
        if "." in hectares and len(hectares.split(".")[1]) == 1:
            ha_rows.setdefault(hectares + "0", []).append(idx)
    for hectares, rows in ha_rows.items():
        if len(set(rows)) == 1:
            out[("hectare", hectares)] = rows[0]
    return out


_LOOKUP = _lookup()


def _clean_number(tok: str) -> bool:
    return tok.isdigit() and not (
        len(tok) > 1 and tok.startswith("0"))


def _spans(tokens: list[str]):
    """(start, end, system, value) area hits.

    Shapes: ``10 alqueires paulista`` /
    ``10alqueires paulista`` / ``24 2 hectares`` (the
    tokenizer splits ``24,2``) / ``24 2ha`` / ``484 ha``
    / ``484ha``. Bare ``10 alqueires`` (no qualifier)
    yields no hit: regionally ambiguous, never guessed.
    """
    hits = []
    n = len(tokens)
    for i, tok in enumerate(tokens):
        m = _ATTACHED_ALQ_RE.match(tok)
        if m and _clean_number(m.group(1)) \
                and i + 1 < n and tokens[i + 1] in _QUALIFIERS:
            hits.append((i, i + 2, tokens[i + 1],
                         m.group(1)))
        m = _ATTACHED_HA_RE.match(tok)
        if m and _clean_number(m.group(1)):
            hits.append((i, i + 1, "hectare", m.group(1)))
        if not _clean_number(tok):
            continue
        nxt = tokens[i + 1] if i + 1 < n else ""
        if nxt in ("alqueire", "alqueires") \
                and i + 2 < n \
                and tokens[i + 2] in _QUALIFIERS:
            hits.append((i, i + 3, tokens[i + 2], tok))
        elif nxt in ("hectare", "hectares", "ha"):
            hits.append((i, i + 2, "hectare", tok))
        elif nxt.isdigit() and len(nxt) <= 2 and i + 2 < n:
            unit = tokens[i + 2]
            if unit in ("hectare", "hectares", "ha"):
                hits.append((i, i + 3, "hectare",
                             f"{tok}.{nxt}"))
            else:
                m = _ATTACHED_HA_RE.match(unit)
                if m and m.group(2) == "ha" \
                        and len(m.group(1)) <= 2:
                    hits.append((i, i + 3, "hectare",
                                 f"{tok}.{m.group(1)}"))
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
        return None  # no rural-land context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one area per query
    start, end, system, value = hits[0]
    row_idx = _LOOKUP.get((system, value))
    if row_idx is None:
        return None  # off-table/ambiguous: never snapped
    leftover = tokens[:start] + tokens[end:]
    if _GUARD_WORDS.intersection(leftover):
        return None  # other system/sense: refuse
    if any(t in _SYSTEMS or any(c.isdigit() for c in t)
           for t in leftover):
        return None  # leftover number/system: refuse
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    return terms, row_idx, tuple(tokens[start:end])


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same land area.

    A bare expression without context is accepted here
    (the caller asserts it is land area); parsing in
    ``transformed_queries`` enforces context/guards.
    Colliding hectare values return ``()`` (ambiguous).
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f)
                 for f in _forms(_TABLE[parsed[1]]))


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent alqueire/hectare rewrites, excl. original."""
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


def search_land_area_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with land-area rescue.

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
        {**hit, "land_area_equivalence": False,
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
                     "land_area_equivalence": True,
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
