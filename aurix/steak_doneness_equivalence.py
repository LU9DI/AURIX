"""Opt-in/shadow PT-BR <-> EN steak doneness equivalence.

Maps beef doneness names (`carne mal passado` <->
`carne rare`, `picanha ao ponto` <-> `picanha medium`)
over a closed declared table. Wrapper only: nothing
here is wired into the default search path, and the
AND search is never modified. Rescue is additive,
capped and annotated, and fires only when the AND
result is empty. See docs/STEAK_DONENESS_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: canonical PT <-> EN, 5 grades.
PT_TO_EN = {
    "mal passado": "rare",
    "ao ponto para mal passado": "medium rare",
    "ao ponto": "medium",
    "ao ponto para bem passado": "medium well",
    "bem passado": "well done",
}
EN_TO_PT = {v: k for k, v in PT_TO_EN.items()}

# Accepted PT variants -> canonical PT (gender/short form).
_PT_VARIANTS = {
    "mal passada": "mal passado",
    "ao ponto para mal": "ao ponto para mal passado",
    "ao ponto para mal passada":
        "ao ponto para mal passado",
    "ao ponto para bem": "ao ponto para bem passado",
    "ao ponto para bem passada":
        "ao ponto para bem passado",
    "bem passada": "bem passado",
}

# Every accepted phrase (token tuple) -> opposite canonical.
_PHRASES = {}
for _pt, _en in PT_TO_EN.items():
    _PHRASES[tuple(_pt.split())] = _en
    _PHRASES[tuple(_en.split())] = _pt
for _variant, _canonical in _PT_VARIANTS.items():
    _PHRASES[tuple(_variant.split())] = PT_TO_EN[_canonical]

CONTEXT = frozenset({
    "carne", "bife", "picanha", "file", "contrafile",
    "alcatra", "maminha", "churrasco", "steak", "beef",
})

# Senses that must never be read as beef doneness: other
# proteins, off-table grades, other ponto/file senses.
GUARDS = frozenset({
    "frango", "galinha", "peixe", "salmao", "atum",
    "camarao", "porco", "suino", "cordeiro", "ovo",
    "omelete", "hamburguer", "selado", "selada", "bleu",
    "azul", "quase", "menos", "mais",
    "onibus", "costura", "cruz", "vista",
    "venda", "taxi", "encontro", "arquivo",
})

_STRAY = frozenset({
    "mal", "bem", "passado", "passada", "ponto",
    "rare", "medium", "well", "done",
})
_TOKEN = re.compile(r"[a-z]+|[0-9]+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed
                   if not unicodedata.combining(c))


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-naming query, or None to refuse.

    Refuses (no snap, ever): missing mandatory beef
    context, guard senses, off-table grades, more than
    one doneness span (PT+EN together included), stray
    doneness vocabulary outside the span, any digit.
    Longest phrase wins over phrases contained in it.
    """
    if not isinstance(query, str):
        return None
    tokens = _TOKEN.findall(_fold(query))
    if not tokens:
        return None
    if any(t.isdigit() for t in tokens):
        return None  # temperature/weight not modelled
    if set(tokens) & GUARDS:
        return None

    found = []  # (start, end_exclusive, replacement)
    for phrase, replacement in _PHRASES.items():
        size = len(phrase)
        for i in range(len(tokens) - size + 1):
            if tuple(tokens[i:i + size]) == phrase:
                found.append((i, i + size, replacement))
    # Keep only maximal spans: drop any span contained in
    # a longer one (ao ponto < ao ponto para mal passado,
    # medium < medium rare, mal passado < longer PT form).
    maximal = [
        span for span in found
        if not any(other != span and other[0] <= span[0]
                   and span[1] <= other[1]
                   and (other[1] - other[0])
                   > (span[1] - span[0])
                   for other in found)
    ]
    if len(maximal) != 1:
        return None
    start, end, replacement = maximal[0]

    outside = tokens[:start] + tokens[end:]
    if not (set(outside) & CONTEXT):
        return None  # mandatory context outside the span
    if set(outside) & _STRAY:
        return None  # leftover doneness vocabulary

    return " ".join(tokens[:start] + replacement.split()
                    + tokens[end:])


def search_with_steak_doneness_rescue(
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
    `steak_doneness_equivalence=True` and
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
        entry["steak_doneness_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
