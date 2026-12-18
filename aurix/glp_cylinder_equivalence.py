"""Opt-in PT-BR GLP cylinder code/mass rescue.

Gap: ``botijao p13`` and ``botijao 13 kg`` /
``13 quilos`` name the same cooking-gas cylinder with
no shared value/system token, so the AND set empties
against a text written the other way. A GLP context
token is mandatory; bare codes/masses, undeclared
codes (P2/P7), off-table masses, other gases/uses and
other mass systems are refused, never snapped. Closed
declared table (6 rows, code number = nominal kg).
Design, guards and frozen synthetic gate:
docs/GLP_CYLINDER_EQUIVALENCE.md. Default
byte-identical; nothing wired into ContentIndex.search.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_ATTACHED_CODE_RE = re.compile(r"^p(\d+)$")
_ATTACHED_MASS_RE = re.compile(r"^(\d+)kg$")
_MAX_TERMS = 20

# Closed declared table: nominal kg per commercial code.
_TABLE: tuple[int, ...] = (5, 8, 13, 20, 45, 90)
_SYSTEMS = ("p", "kg", "quilos", "quilogramas")
_CONTEXT = frozenset({
    "botijao", "gas", "glp", "vasilhame", "cozinha"})
# Other gases/uses/systems/senses: refuse when present
# OUTSIDE the matched span.
_GUARD_WORDS = frozenset({
    "oxigenio", "acetileno", "helio", "nitrogenio",
    "argonio", "co2", "solda", "medicinal", "industrial",
    "camping", "lampiao", "fogareiro", "gramas", "g",
    "libras", "tonelada", "litros", "preco", "reais",
    "aluguel"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _forms(kg: int) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    n = str(kg)
    return (
        (f"p{n}",), ("p", n),
        (n, "kg"), (f"{n}kg",),
        (n, "quilos"), (n, "quilogramas"))


def _clean_number(tok: str) -> bool:
    return tok.isdigit() and not (
        len(tok) > 1 and tok.startswith("0"))


def _spans(tokens: list[str]):
    """(start, end, kg) cylinder-expression hits.

    Shapes: ``p13`` / ``p 13`` / ``13 kg`` / ``13kg`` /
    ``13 quilos`` / ``13 quilogramas``. Only declared
    table values hit; off-table codes/masses yield no
    hit and are never snapped.
    """
    hits = []
    n = len(tokens)
    for i, tok in enumerate(tokens):
        m = _ATTACHED_CODE_RE.match(tok) or \
            _ATTACHED_MASS_RE.match(tok)
        if m and _clean_number(m.group(1)) \
                and int(m.group(1)) in _TABLE:
            hits.append((i, i + 1, int(m.group(1))))
        if tok == "p" and i + 1 < n \
                and _clean_number(tokens[i + 1]) \
                and int(tokens[i + 1]) in _TABLE:
            hits.append((i, i + 2, int(tokens[i + 1])))
        if _clean_number(tok) and int(tok) in _TABLE \
                and i + 1 < n and tokens[i + 1] in (
                    "kg", "quilos", "quilogramas"):
            hits.append((i, i + 2, int(tok)))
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
    """(terms w/ placeholder span, kg, matched)."""
    tokens = _tokens(query)
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no GLP context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one cylinder per query
    start, end, kg = hits[0]
    leftover = tokens[:start] + tokens[end:]
    if _GUARD_WORDS.intersection(leftover):
        return None  # other gas/use/system: refuse
    if any(t in _SYSTEMS or any(c.isdigit() for c in t)
           for t in leftover):
        return None  # leftover number/system: refuse
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    return terms, kg, tuple(tokens[start:end])


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same GLP cylinder.

    A bare expression without context is accepted here
    (the caller asserts it is a GLP cylinder); parsing
    in ``transformed_queries`` enforces context/guards.
    Undeclared codes/masses return ``()``.
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f) for f in _forms(parsed[1]))


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent code/mass rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, kg, matched = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _forms(kg):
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


def search_glp_cylinder_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with GLP cylinder rescue.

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
        {**hit, "glp_cylinder_equivalence": False,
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
                     "glp_cylinder_equivalence": True,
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
