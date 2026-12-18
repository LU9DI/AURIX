"""Opt-in/shadow PT-BR <-> EN martial-arts belt colour.

Maps belt naming (`judo faixa preta` <-> `judo black
belt`, word order flipped) over a closed declared table.
Naming only: same colour does not imply same rank across
arts, and no grade ordering is modelled. Wrapper only:
nothing here is wired into the default search path, and
the AND search is never modified. Rescue is additive,
capped and annotated, and fires only when the AND result
is empty. See docs/MARTIAL_BELT_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: canonical PT <-> EN, 10 colours.
PT_TO_EN = {
    "branca": "white",
    "cinza": "grey",
    "amarela": "yellow",
    "laranja": "orange",
    "verde": "green",
    "azul": "blue",
    "roxa": "purple",
    "marrom": "brown",
    "vermelha": "red",
    "preta": "black",
}
EN_TO_PT = {v: k for k, v in PT_TO_EN.items()}

# Accepted variants -> canonical colour, per side.
_PT_VARIANTS = {
    "brancas": "branca",
    "cinzas": "cinza",
    "amarelas": "amarela",
    "laranjas": "laranja",
    "verdes": "verde",
    "azuis": "azul",
    "roxas": "roxa",
    "marrons": "marrom",
    "vermelhas": "vermelha",
    "pretas": "preta",
}
_EN_VARIANTS = {"gray": "grey"}

_PT_COLOURS = {**{c: c for c in PT_TO_EN}, **_PT_VARIANTS}
_EN_COLOURS = {**{c: c for c in EN_TO_PT}, **_EN_VARIANTS}

CONTEXT = frozenset({
    "judo", "karate", "jiujitsu", "taekwondo",
    "kungfu", "aikido", "hapkido", "tatame",
    "dojo", "marciais", "martial", "graduacao",
    "sensei", "kimono",
})

# Senses that must never be read as a martial-arts belt:
# faixa as crosswalk/age/salary/price/Gaza/coastal/sand/
# domain band, championship belt, off-table colours.
GUARDS = frozenset({
    "pedestre", "etaria", "salarial", "preco",
    "gaza", "litoral", "areia", "dominio",
    "transito", "rodovia",
    "cinturao", "campeao", "boxe", "mma", "ufc",
    "tinta", "cabelo", "roupa",
    "rosa", "dourada", "coral", "prateada",
    "pink", "gold", "silver",
})

_TOKEN = re.compile(r"[a-z]+|[0-9]+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed
                   if not unicodedata.combining(c))


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-naming query, or None to refuse.

    Refuses (no snap, ever): missing mandatory martial
    context, guard senses, off-table colours, more than
    one belt span (PT+EN together included), a stray
    faixa/belt/colour token outside the span, any digit
    (dan/kyu numbering not modelled).
    """
    if not isinstance(query, str):
        return None
    tokens = _TOKEN.findall(_fold(query))
    if not tokens:
        return None
    if any(t.isdigit() for t in tokens):
        return None  # dan/kyu numbering not modelled
    if set(tokens) & GUARDS:
        return None

    spans = []  # (start, replacement tokens)
    i = 0
    while i < len(tokens) - 1:
        a, b = tokens[i], tokens[i + 1]
        if a in ("faixa", "faixas") and b in _PT_COLOURS:
            en = PT_TO_EN[_PT_COLOURS[b]]
            spans.append((i, [en, "belt"]))
            i += 2
            continue
        if a in _EN_COLOURS and b in ("belt", "belts"):
            pt = EN_TO_PT[_EN_COLOURS[a]]
            spans.append((i, ["faixa", pt]))
            i += 2
            continue
        i += 1
    if len(spans) != 1:
        return None
    start, replacement = spans[0]

    outside = tokens[:start] + tokens[start + 2:]
    # No stray belt/colour token may survive outside.
    stray = ({"faixa", "faixas", "belt", "belts"}
             | set(_PT_COLOURS) | set(_EN_COLOURS))
    if set(outside) & stray:
        return None
    if not (set(outside) & CONTEXT):
        return None  # mandatory context outside the span

    return " ".join(tokens[:start] + replacement
                    + tokens[start + 2:])


def search_with_martial_belt_rescue(
    search_fn: Callable[[str, int], list],
    query: str,
    limit: int = 10,
) -> list:
    """AND first, untouched; rescue only on empty AND.

    `search_fn(query, limit)` returns a list of results
    (dicts). Non-empty results are returned exactly as
    received. On empty AND, retries once with the
    equivalent naming, capped at floor(limit*3/10),
    annotating each rescued dict with
    `martial_belt_equivalence=True` and
    `transformed_query`. Non-dict results are wrapped.
    """
    results = search_fn(query, limit)
    if results:
        return results
    cap = (limit * 3) // 10
    if cap <= 0:
        return results
    transformed = equivalent_query(query)
    if transformed is None:
        return results
    rescued = search_fn(transformed, cap)[:cap]
    annotated: list[Any] = []
    for item in rescued:
        entry = dict(item) if isinstance(item, dict) \
            else {"result": item}
        entry["martial_belt_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
