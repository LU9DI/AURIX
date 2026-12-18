"""Opt-in/shadow PT-BR photo print size equivalence.

Maps nominal cm <-> inch print sizes (`foto 10x15`
<-> `foto 4x6`) over a closed declared table.
Wrapper only: nothing here is wired into the default
search path, and the AND search is never modified.
Rescue is additive, capped and annotated, and fires
only when the AND result is empty.
See docs/PHOTO_PRINT_SIZE_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: the only pairs this slice knows.
CM_TO_INCH = {
    "10x15": "4x6",
    "13x18": "5x7",
    "15x21": "6x8",
    "20x25": "8x10",
    "20x30": "8x12",
    "30x45": "12x18",
}
INCH_TO_CM = {v: k for k, v in CM_TO_INCH.items()}

CONTEXT = frozenset(
    {"foto", "fotos", "fotografia", "fotografica",
     "fotografico", "revelacao", "impressao",
     "moldura", "molduras", "retrato", "retratos"}
)

# Senses that must never be read as print size:
# screens, paper sizes, bedding, tyres, tile, boards,
# glazing and soft furnishings.
GUARDS = frozenset(
    {"tela", "monitor", "tv", "celular", "notebook",
     "a4", "a3", "carta", "oficio",
     "colchao", "cama", "pneu",
     "azulejo", "piso", "porcelanato", "revestimento",
     "madeira", "mdf", "vidro", "janela",
     "tapete", "cortina", "mm"}
)

_CM_UNITS = frozenset({"cm", "centimetro", "centimetros"})
_INCH_UNITS = frozenset({"pol", "polegada", "polegadas"})
_TOKEN = re.compile(r"[0-9]+x[0-9]+[a-z]*|[a-z]+[0-9]+|[a-z]+|[0-9]+")
_PAIR = re.compile(r"^([0-9]+)x([0-9]+)([a-z]*)$")
_X_SUFFIX = re.compile(r"^x([0-9]+)$")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _replacement(pair: str, unit: Optional[str]) -> Optional[str]:
    """Opposite-side pair, or None if off-table/unit clash."""
    if pair in CM_TO_INCH:
        if unit is not None and unit not in _CM_UNITS:
            return None
        return CM_TO_INCH[pair]
    if pair in INCH_TO_CM:
        if unit is not None and unit not in _INCH_UNITS:
            return None
        return INCH_TO_CM[pair]
    return None  # off-table/reversed: refuse, never snap


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-spelling query, or None to refuse.

    Refuses (no snap, ever): missing mandatory context,
    guard senses, off-table/reversed pairs, unit clashes,
    more than one pair, leftover digits, decimals, and
    anything without exactly one recognisable size span.
    """
    if not isinstance(query, str):
        return None
    folded = _fold(query)
    tokens = _TOKEN.findall(folded)
    if not tokens:
        return None
    if re.search(r"[0-9][.,][0-9]", folded):
        return None  # decimals are not sizes here
    if set(tokens) & GUARDS:
        return None

    spans = []  # (start_idx, end_idx_exclusive, replacement)
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        pair = unit = None
        end = None
        match = _PAIR.match(tok)
        if match:
            pair = "%sx%s" % (match.group(1), match.group(2))
            unit = match.group(3) or None
            end = i + 1
        elif tok.isdigit() and i + 2 < len(tokens) \
                and tokens[i + 1] == "x" and tokens[i + 2].isdigit():
            pair = "%sx%s" % (tok, tokens[i + 2])
            end = i + 3
        elif tok.isdigit() and i + 1 < len(tokens) \
                and _X_SUFFIX.match(tokens[i + 1]):
            pair = "%sx%s" % (tok, _X_SUFFIX.match(tokens[i + 1]).group(1))
            end = i + 2
        elif any(c.isdigit() for c in tok):
            return None  # leftover digit form, e.g. quantity
        if pair is None:
            i += 1
            continue
        start = i
        # Optional unit token after (or before) the pair is
        # part of the span; a clashing unit refuses below.
        if unit is None and end < len(tokens) \
                and tokens[end] in _CM_UNITS | _INCH_UNITS:
            unit = tokens[end]
            end += 1
        if unit is None and start > 0 \
                and tokens[start - 1] in _CM_UNITS | _INCH_UNITS:
            unit = tokens[start - 1]
            start -= 1
        replacement = _replacement(pair, unit)
        if replacement is None:
            return None
        spans.append((start, end, replacement))
        i = end
    if len(spans) != 1:
        return None
    start, end, replacement = spans[0]

    outside = tokens[:start] + tokens[end:]
    if not (set(outside) & CONTEXT):
        return None  # mandatory context outside the span
    if set(outside) & (_CM_UNITS | _INCH_UNITS):
        return None  # stray unit not attached to the pair

    return " ".join(tokens[:start] + [replacement] + tokens[end:])


def search_with_photo_print_size_rescue(
    search_fn: Callable[[str, int], list],
    query: str,
    limit: int = 10,
) -> list:
    """AND first, untouched; rescue only on empty AND.

    `search_fn(query, limit)` returns a list of results
    (dicts). Non-empty results are returned exactly as
    received. On empty AND, retries once with the
    equivalent spelling, capped at floor(limit*3/10),
    annotating each rescued dict with
    `photo_print_size_equivalence=True` and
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
        entry = dict(item) if isinstance(item, dict) else {"result": item}
        entry["photo_print_size_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
