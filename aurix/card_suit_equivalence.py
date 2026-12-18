"""Opt-in/shadow PT-BR <-> EN card suit equivalence.

Maps playing-card suit names (`carta copas` <->
`carta hearts`, `naipe espadas` <-> `naipe spades`)
over a closed declared table. Wrapper only: nothing
here is wired into the default search path, and the
AND search is never modified. Rescue is additive,
capped and annotated, and fires only when the AND
result is empty. See docs/CARD_SUIT_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: canonical PT <-> EN, 4 suits.
PT_TO_EN = {
    "copas": "hearts",
    "ouros": "diamonds",
    "paus": "clubs",
    "espadas": "spades",
}
EN_TO_PT = {v: k for k, v in PT_TO_EN.items()}

# Accepted singular variants -> canonical form, per side.
_PT_VARIANTS = {
    "copa": "copas",
    "ouro": "ouros",
    "pau": "paus",
    "espada": "espadas",
}
_EN_VARIANTS = {
    "heart": "hearts",
    "diamond": "diamonds",
    "club": "clubs",
    "spade": "spades",
}

# Every accepted suit token -> opposite canonical plural.
_TOKEN_TO_OPPOSITE = {}
for _pt, _en in PT_TO_EN.items():
    _TOKEN_TO_OPPOSITE[_pt] = _en
    _TOKEN_TO_OPPOSITE[_en] = _pt
for _variant, _canonical in _PT_VARIANTS.items():
    _TOKEN_TO_OPPOSITE[_variant] = PT_TO_EN[_canonical]
for _variant, _canonical in _EN_VARIANTS.items():
    _TOKEN_TO_OPPOSITE[_variant] = EN_TO_PT[_canonical]

CONTEXT = frozenset({
    "carta", "cartas", "baralho", "naipe", "naipes",
    "truco", "poker", "poquer", "buraco", "canastra",
    "sueca", "bridge", "card", "cards", "deck", "suit",
})

# Senses that must never be read as a French-deck suit:
# copa as cup/tournament, ouro as gold, pau as stick,
# espada as sword, off-table/other-deck naming.
GUARDS = frozenset({
    "mundo", "futebol", "vinho", "cristal", "cozinha",
    "anel", "alianca", "joia", "mineracao", "garimpo",
    "madeira", "lenha", "arvore",
    "samurai", "medieval", "guerra",
    "diamante", "diamantes", "trevo", "trevos",
    "coracao", "coracoes", "coringa", "joker",
    "tarot", "taro", "espanhol",
})

_TOKEN = re.compile(r"[a-z]+|[0-9]+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed
                   if not unicodedata.combining(c))


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-naming query, or None to refuse.

    Refuses (no snap, ever): missing mandatory card
    context, guard senses, off-table suit names, more
    than one suit span (PT+EN together included), any
    digit (digit rank not modelled).
    """
    if not isinstance(query, str):
        return None
    tokens = _TOKEN.findall(_fold(query))
    if not tokens:
        return None
    if any(t.isdigit() for t in tokens):
        return None  # digit rank not modelled
    if set(tokens) & GUARDS:
        return None

    spans = [i for i, t in enumerate(tokens)
             if t in _TOKEN_TO_OPPOSITE]
    if len(spans) != 1:
        return None
    start = spans[0]
    replacement = _TOKEN_TO_OPPOSITE[tokens[start]]

    outside = tokens[:start] + tokens[start + 1:]
    if not (set(outside) & CONTEXT):
        return None  # mandatory context outside the span

    return " ".join(tokens[:start] + [replacement]
                    + tokens[start + 1:])


def search_with_card_suit_rescue(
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
    `card_suit_equivalence=True` and `transformed_query`.
    Non-dict results are wrapped.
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
        entry["card_suit_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
