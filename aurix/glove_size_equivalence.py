"""Opt-in/shadow PT-BR work-glove size equivalence.

Maps number <-> letter glove sizes (`luva tamanho 9`
<-> `luva tamanho g`) over a closed declared table.
Wrapper only: nothing here is wired into the default
search path, and the AND search is never modified.
Rescue is additive, capped and annotated, and fires
only when the AND result is empty.
See docs/GLOVE_SIZE_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: the only pairs this slice knows.
NUMBER_TO_LETTER = {6: "pp", 7: "p", 8: "m", 9: "g",
                    10: "gg", 11: "xg"}
LETTER_TO_NUMBER = {v: k for k, v in NUMBER_TO_LETTER.items()}

CONTEXT = frozenset({"luva", "luvas"})

# Senses that must never be read as work-glove size:
# pipe-fitting "luva", sport gloves, disposable gloves
# (letter only), oven mitts, and measurements.
GUARDS = frozenset(
    {"pvc", "cano", "tubo", "conexao", "joelho",
     "hidraulico", "hidraulica", "rosca", "soldavel",
     "boxe", "mma", "muay", "goleiro", "futebol",
     "oz", "onca", "oncas",
     "cirurgica", "cirurgico", "procedimento", "latex",
     "nitrilica", "nitrilico", "vinil", "descartavel",
     "descartaveis", "forno", "cozinha",
     "cm", "mm", "metro", "metros", "polegada",
     "polegadas", "grama", "gramas"}
)

_TOKEN = re.compile(r"[a-z]+[0-9]+|[a-z]+|[0-9]+")
# Words that may immediately precede a size and belong
# to the size span (dropped when transforming, so the
# retry is a clean AND query).
_SPAN_PREFIXES = frozenset({"tamanho", "tam", "n", "no", "numero"})


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-spelling query, or None to refuse.

    Refuses (no snap, ever): missing mandatory context,
    guard senses, off-table sizes, more than one size,
    leftover digits, and anything without exactly one
    recognisable size span.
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
    for i, tok in enumerate(tokens):
        if tok.isdigit():
            number = int(tok)
            if number not in NUMBER_TO_LETTER:
                return None  # off-table: refuse, never snap
            start = i
            if i > 0 and tokens[i - 1] in _SPAN_PREFIXES:
                start = i - 1
            spans.append((start, i + 1, NUMBER_TO_LETTER[number]))
        elif tok in LETTER_TO_NUMBER:
            start = i
            if i > 0 and tokens[i - 1] in _SPAN_PREFIXES:
                start = i - 1
            spans.append((start, i + 1, str(LETTER_TO_NUMBER[tok])))
        elif any(c.isdigit() for c in tok):
            return None  # e.g. 25mm, g9: leftover form
    if len(spans) != 1:
        return None
    start, end, replacement = spans[0]

    outside = tokens[:start] + tokens[end:]
    if not (set(outside) & CONTEXT):
        return None  # mandatory context outside the span

    return " ".join(tokens[:start] + [replacement] + tokens[end:])


def search_with_glove_size_rescue(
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
    `glove_size_equivalence=True` and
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
        entry["glove_size_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
