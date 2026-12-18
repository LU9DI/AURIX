"""Opt-in PT-BR adult shoe-size BR/EU/cm/mm rescue.

Gap: ``tenis tamanho 42``, ``tenis 42 br``,
``tenis eu 44`` and ``tenis 28,0 cm`` / ``280 mm``
name the same adult shoe size with no shared
value/system token, so the AND set empties against
a text written the other way. A footwear context
token is mandatory; off-table values, child sizes,
US/UK systems and other senses (clothing size,
tenis the sport) are refused, never snapped.
Closed declared table (BR 33..45, EU = BR+2, cm
unique per row). Design, guards and frozen
synthetic gate: docs/SHOE_SIZE_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_ATTACHED_RE = re.compile(r"^(\d+)(br|eu|cm|mm)$")
_MAX_TERMS = 20

# Closed declared table: (br, eu, cm); mm = cm*10.
# One declared convention (brand tables vary); every
# eu/cm/mm value is unique, so reverse is exact.
_TABLE: tuple[tuple[int, int, str], ...] = (
    (33, 35, "22.0"), (34, 36, "22.7"),
    (35, 37, "23.3"), (36, 38, "24.0"),
    (37, 39, "24.7"), (38, 40, "25.3"),
    (39, 41, "26.0"), (40, 42, "26.7"),
    (41, 43, "27.3"), (42, 44, "28.0"),
    (43, 45, "28.7"), (44, 46, "29.3"),
    (45, 47, "30.0"),
)
_SYSTEMS = ("br", "eu", "cm", "mm")
_CONTEXT = frozenset({
    "tenis", "sapato", "sapatos", "calcado",
    "calcados", "sandalia", "bota", "botas",
    "chinelo", "chuteira", "sapatilha", "mocassim",
    "palmilha"})
# Other senses / systems / scales: refuse when
# present OUTSIDE the matched span.
_GUARD_WORDS = frozenset({
    "roupa", "camiseta", "blusa", "calca", "vestido",
    "quadra", "raquete", "bola", "jogo", "campeonato",
    "salto", "preco", "reais", "modelo", "ano",
    "idade", "infantil", "crianca", "bebe", "us",
    "uk", "polegadas", "aro", "pneu"})
_IMPLICIT = ("tamanho", "tam", "numero")


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _mm(cm: str) -> int:
    whole, frac = cm.split(".")
    return int(whole) * 10 + int(frac)


def _forms(row: tuple[int, int, str]
           ) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    br, eu, cm = row
    whole, frac = cm.split(".")
    mm = _mm(cm)
    out: list[tuple[str, ...]] = [
        (str(br), "br"), ("br", str(br)),
        (f"{br}br",), ("tamanho", str(br)),
        (str(br),),
        (str(eu), "eu"), ("eu", str(eu)),
        (f"{eu}eu",),
        (whole, frac, "cm"), (whole, f"{frac}cm"),
        (str(mm), "mm"), (f"{mm}mm",)]
    if frac == "0":  # declared .0 integer cm form
        out.append((whole, "cm"))
        out.append((f"{whole}cm",))
    return tuple(out)


def _lookup() -> dict[tuple[str, str], int]:
    """(system, value) -> table row index."""
    out: dict[tuple[str, str], int] = {}
    for idx, (br, eu, cm) in enumerate(_TABLE):
        out[("br", str(br))] = idx
        out[("eu", str(eu))] = idx
        out[("cm", cm)] = idx
        if cm.endswith(".0"):
            out[("cm", cm[:-2])] = idx
        out[("mm", str(_mm(cm)))] = idx
    return out


_LOOKUP = _lookup()


def _spans(tokens: list[str]):
    """(start, end, system, value, priority) hits.

    Shapes: ``42 br`` / ``br 42`` / ``42br`` /
    ``eu 44`` / ``28 0 cm`` (tokenizer splits
    ``28,0``) / ``28 0cm`` / ``280 mm`` /
    implicit-BR ``tamanho 42`` and bare ``42``
    (priority 0, explicit systems win overlaps).
    """
    hits = []
    for i, tok in enumerate(tokens):
        m = _ATTACHED_RE.match(tok)
        if m and not (len(m.group(1)) > 1
                      and m.group(1).startswith("0")):
            hits.append((i, i + 1, m.group(2),
                         m.group(1), 1))
        if tok in ("br", "eu") and i + 1 < len(tokens) \
                and tokens[i + 1].isdigit() \
                and not (len(tokens[i + 1]) > 1
                         and tokens[i + 1].startswith("0")):
            hits.append((i, i + 2, tok,
                         tokens[i + 1], 1))
        if tok in _IMPLICIT and i + 1 < len(tokens) \
                and tokens[i + 1].isdigit():
            hits.append((i, i + 2, "br",
                         tokens[i + 1], 0))
        if not tok.isdigit():
            continue
        if len(tok) > 1 and tok.startswith("0"):
            continue  # leading zero: code, not a size
        if i + 1 < len(tokens) \
                and tokens[i + 1] in _SYSTEMS:
            hits.append((i, i + 2, tokens[i + 1], tok, 1))
        if i + 2 < len(tokens) and len(tokens[i + 1]) == 1 \
                and tokens[i + 1].isdigit() \
                and tokens[i + 2] == "cm":
            hits.append((i, i + 3, "cm",
                         f"{tok}.{tokens[i + 1]}", 1))
        if i + 1 < len(tokens):
            m3 = _ATTACHED_RE.match(tokens[i + 1])
            if m3 and m3.group(2) == "cm" \
                    and len(m3.group(1)) == 1:
                hits.append((i, i + 2, "cm",
                             f"{tok}.{m3.group(1)}", 1))
        # Bare implicit-BR size (context enforced
        # by the caller; lowest overlap priority).
        hits.append((i, i + 1, "br", tok, 0))
    # Explicit/longest span wins where shapes overlap.
    hits.sort(key=lambda h: (-h[4], -(h[1] - h[0]), h[0]))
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
        return None  # no footwear context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one size per query
    start, end, system, value, _prio = hits[0]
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
    """Index-token forms of the same shoe size.

    A bare expression without context is accepted here
    (the caller asserts it is a shoe size); parsing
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
    """Equivalent BR/EU/cm/mm rewrites, excl. original."""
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


def search_shoe_size_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with shoe-size rescue.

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
        {**hit, "shoe_size_equivalence": False,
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
                     "shoe_size_equivalence": True,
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
