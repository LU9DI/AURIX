"""Opt-in/shadow PT-BR <-> EN chess piece equivalence.

Maps chess piece names (`xadrez cavalo` <->
`xadrez knight`, `tabuleiro peao` <-> `tabuleiro pawn`)
over a closed declared table. Wrapper only: nothing
here is wired into the default search path, and the
AND search is never modified. Rescue is additive,
capped and annotated, and fires only when the AND
result is empty. See docs/CHESS_PIECE_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: canonical PT <-> EN, 6 pieces.
PT_TO_EN = {
    "rei": "king",
    "rainha": "queen",
    "torre": "rook",
    "bispo": "bishop",
    "cavalo": "knight",
    "peao": "pawn",
}
EN_TO_PT = {v: k for k, v in PT_TO_EN.items()}

# Accepted variants -> canonical form, per side.
_PT_VARIANTS = {
    "dama": "rainha",
    "reis": "rei",
    "rainhas": "rainha",
    "torres": "torre",
    "bispos": "bispo",
    "cavalos": "cavalo",
    "peoes": "peao",
}
_EN_VARIANTS = {
    "kings": "king",
    "queens": "queen",
    "rooks": "rook",
    "bishops": "bishop",
    "knights": "knight",
    "pawns": "pawn",
}

# Every accepted piece token -> opposite canonical singular.
_TOKEN_TO_OPPOSITE = {}
for _pt, _en in PT_TO_EN.items():
    _TOKEN_TO_OPPOSITE[_pt] = _en
    _TOKEN_TO_OPPOSITE[_en] = _pt
for _variant, _canonical in _PT_VARIANTS.items():
    _TOKEN_TO_OPPOSITE[_variant] = PT_TO_EN[_canonical]
for _variant, _canonical in _EN_VARIANTS.items():
    _TOKEN_TO_OPPOSITE[_variant] = EN_TO_PT[_canonical]

CONTEXT = frozenset({
    "xadrez", "chess", "tabuleiro", "board",
    "peca", "pecas", "piece", "pieces",
    "xeque", "check", "xequemate", "checkmate",
    "gambito", "gambit", "roque", "castling",
})

# Senses that must never be read as a chess piece:
# rei as carnival king, rainha as bee, torre as
# building, bispo as clergy, cavalo as horse, peao as
# labourer, off-table/other-game naming.
GUARDS = frozenset({
    "carnaval", "coroa",
    "abelha",
    "predio", "edificio",
    "igreja", "catolico", "papa",
    "animal", "fazenda", "hipismo",
    "obra", "construcao", "pedreiro",
    "castle", "elefante", "camelo",
    "damas", "checkers", "draughts",
    "shogi", "xiangqi",
})

_TOKEN = re.compile(r"[a-z]+|[0-9]+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed
                   if not unicodedata.combining(c))


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-naming query, or None to refuse.

    Refuses (no snap, ever): missing mandatory chess
    context, guard senses, off-table piece names, more
    than one piece span (PT+EN together included), any
    digit (algebraic notation not modelled).
    """
    if not isinstance(query, str):
        return None
    tokens = _TOKEN.findall(_fold(query))
    if not tokens:
        return None
    if any(t.isdigit() for t in tokens):
        return None  # algebraic notation not modelled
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


def search_with_chess_piece_rescue(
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
    `chess_piece_equivalence=True` and `transformed_query`.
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
        entry["chess_piece_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
