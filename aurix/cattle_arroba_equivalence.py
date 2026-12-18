"""Opt-in PT-BR cattle arroba/kg rescue.

Gap: ``boi 18 arrobas`` and ``boi 270 kg`` / ``270
quilos`` name the same carcass weight with no shared
value/system token, so the AND set empties against a
text written the other way. A cattle context token is
mandatory; off-table weights, live-weight sense,
digital/other-goods arroba, other systems and bare
numbers (incl. the ``18@`` symbol form, whose ``@``
the tokenizer drops) are refused, never snapped.
Closed declared table (12 rows, 1 arroba = 15 kg
exact). Design, guards and frozen synthetic gate:
docs/CATTLE_ARROBA_EQUIVALENCE.md. Default
byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_ATTACHED_RE = re.compile(
    r"^(\d+)(arrobas|arroba|quilogramas|quilos|kg)$")
_MAX_TERMS = 20

# Closed declared table: (arrobas, kg), kg = arrobas*15
# exact in every row; every value unique per system,
# so reverse lookup is exact.
_TABLE: tuple[tuple[int, int], ...] = (
    (6, 90), (8, 120), (10, 150), (12, 180),
    (14, 210), (15, 225), (16, 240), (17, 255),
    (18, 270), (19, 285), (20, 300), (22, 330))
_SYSTEMS = ("arroba", "arrobas", "kg", "quilos",
            "quilogramas")
_CONTEXT = frozenset({
    "boi", "vaca", "novilho", "novilha", "garrote",
    "bezerro", "bezerra", "nelore", "gado", "carcaca",
    "pecuaria", "frigorifico", "abate"})
# Other senses/systems: refuse when present OUTSIDE
# the matched span.
_GUARD_WORDS = frozenset({
    "vivo", "viva", "rendimento", "email", "instagram",
    "usuario", "login", "cafe", "algodao", "acucar",
    "saca", "sacas", "porco", "frango", "cavalo",
    "tonelada", "toneladas", "gramas", "libras",
    "preco", "reais", "idade", "meses", "anos"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _forms(row: tuple[int, int]
           ) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    arr, kg = row
    out: list[tuple[str, ...]] = [
        (str(arr), "arrobas"), (str(arr), "arroba"),
        (f"{arr}arrobas",),
        (str(kg), "kg"), (f"{kg}kg",),
        (str(kg), "quilos"), (str(kg), "quilogramas")]
    return tuple(dict.fromkeys(out))


def _lookup() -> dict[tuple[str, str], int]:
    """(system, value) -> table row index."""
    out: dict[tuple[str, str], int] = {}
    for idx, (arr, kg) in enumerate(_TABLE):
        out[("arroba", str(arr))] = idx
        out[("kg", str(kg))] = idx
    return out


_LOOKUP = _lookup()


def _system(word: str) -> str:
    return "arroba" if word.startswith("arroba") else "kg"


def _spans(tokens: list[str]):
    """(start, end, system, value) weight hits.

    Shapes: ``18 arrobas`` / ``18arrobas`` / ``270 kg``
    / ``270kg`` / ``270 quilos`` / ``270 quilogramas``.
    No bare-number shape (``18@`` tokenizes to ``18``).
    """
    hits = []
    n = len(tokens)
    for i, tok in enumerate(tokens):
        m = _ATTACHED_RE.match(tok)
        if m and not (len(m.group(1)) > 1
                      and m.group(1).startswith("0")):
            hits.append((i, i + 1, _system(m.group(2)),
                         m.group(1)))
        if not tok.isdigit():
            continue
        if len(tok) > 1 and tok.startswith("0"):
            continue  # leading zero: code, not a weight
        nxt = tokens[i + 1] if i + 1 < n else ""
        if nxt in _SYSTEMS:
            hits.append((i, i + 2, _system(nxt), tok))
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
        return None  # no cattle context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one weight per query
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
    """Index-token forms of the same cattle weight.

    A bare expression without context is accepted here
    (the caller asserts it is cattle weight); parsing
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
    """Equivalent arroba/kg rewrites, excl. original."""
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


def search_cattle_arroba_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with cattle-arroba rescue.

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
        {**hit, "cattle_arroba_equivalence": False,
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
                     "cattle_arroba_equivalence": True,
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
