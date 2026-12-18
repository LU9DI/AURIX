"""Opt-in PT-BR engine-power cv <-> kW <-> hp rescue.

Gap: ``potencia 100 cv``, ``potencia 73,5 kw`` and
``potencia 98,6 hp`` name the same power with no shared
value/unit token, so the AND set empties against a text
written the other way. A power context token is
mandatory; off-ladder values and other senses (cv =
curriculo, hp = brand, kwh = energy) are refused, never
snapped. Closed declared table (34 cv ladder values,
exact factors, half-up one decimal). Design, guards and
frozen synthetic gate: docs/POWER_UNIT_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_ATTACHED_RE = re.compile(r"^(\d+)(cv|kw|hp)$")
_MAX_TERMS = 20

# Closed declared table: (cv, kw, hp); kw/hp are the
# exact-factor values rounded half-up to one decimal
# (1 cv = 0.73549875 kW = 75/76.040224 hp). Rounded
# kw/hp are unique across the ladder: reverse is exact.
_TABLE: tuple[tuple[int, str, str], ...] = (
    (60, "44.1", "59.2"), (70, "51.5", "69.0"),
    (75, "55.2", "74.0"), (80, "58.8", "78.9"),
    (85, "62.5", "83.8"), (90, "66.2", "88.8"),
    (95, "69.9", "93.7"), (100, "73.5", "98.6"),
    (105, "77.2", "103.6"), (110, "80.9", "108.5"),
    (115, "84.6", "113.4"), (120, "88.3", "118.4"),
    (125, "91.9", "123.3"), (130, "95.6", "128.2"),
    (135, "99.3", "133.2"), (140, "103.0", "138.1"),
    (145, "106.6", "143.0"), (150, "110.3", "147.9"),
    (160, "117.7", "157.8"), (170, "125.0", "167.7"),
    (180, "132.4", "177.5"), (190, "139.7", "187.4"),
    (200, "147.1", "197.3"), (220, "161.8", "217.0"),
    (240, "176.5", "236.7"), (250, "183.9", "246.6"),
    (260, "191.2", "256.4"), (280, "205.9", "276.2"),
    (300, "220.6", "295.9"), (320, "235.4", "315.6"),
    (350, "257.4", "345.2"), (400, "294.2", "394.5"),
    (450, "331.0", "443.8"), (500, "367.7", "493.2"),
)
_UNITS = ("cv", "kw", "hp")
_CONTEXT = frozenset({
    "potencia", "motor", "carro", "moto", "veiculo",
    "automovel"})
# Other senses / energy / different quantity: refuse
# when present OUTSIDE the matched span.
_GUARD_WORDS = frozenset({
    "curriculo", "emprego", "vaga", "impressora",
    "notebook", "consumo", "energia", "kwh", "conta",
    "luz", "torque", "watts", "watt"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _forms(row: tuple[int, str, str]
           ) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    cv, kw, hp = row
    out: list[tuple[str, ...]] = [
        (str(cv), "cv"), (f"{cv}cv",)]
    for value, unit in ((kw, "kw"), (hp, "hp")):
        whole, frac = value.split(".")
        out.append((whole, frac, unit))
        out.append((whole, f"{frac}{unit}"))
        if frac == "0":  # declared .0 integer form
            out.append((whole, unit))
            out.append((f"{whole}{unit}",))
    return tuple(out)


def _lookup() -> dict[tuple[str, str], int]:
    """(unit, value) -> table row index."""
    out: dict[tuple[str, str], int] = {}
    for idx, (cv, kw, hp) in enumerate(_TABLE):
        out[("cv", str(cv))] = idx
        for value, unit in ((kw, "kw"), (hp, "hp")):
            out[(unit, value)] = idx
            if value.endswith(".0"):
                out[(unit, value[:-2])] = idx
    return out


_LOOKUP = _lookup()


def _spans(tokens: list[str]):
    """(start, end, unit, value) power-expression hits.

    Shapes: ``100 cv``, ``100cv``, ``73 5 kw`` (the
    tokenizer splits ``73,5``), ``73 5kw``.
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
                and tokens[i + 1].isdigit():
            unit_tok = tokens[i + 2]
            m2 = _ATTACHED_RE.match(unit_tok)
            if unit_tok in _UNITS:
                hits.append((i, i + 3, unit_tok,
                             f"{tok}.{tokens[i + 1]}"))
            elif m2 and m2.group(1) == tokens[i + 1]:
                pass  # handled below via 2-token shape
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
        return None  # no power context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one power value per query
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
    """Index-token forms of the same power.

    A bare expression without context is accepted here
    (the caller asserts it is engine power); parsing in
    ``transformed_queries`` enforces context/guards.
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f)
                 for f in _forms(_TABLE[parsed[1]]))


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent cv/kW/hp rewrites, excl. original."""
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


def search_power_unit_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with cv/kW/hp power rescue.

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
        {**hit, "power_unit_equivalence": False,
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
                     "power_unit_equivalence": True,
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
