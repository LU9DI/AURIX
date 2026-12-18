"""Opt-in/shadow PT-BR lamp LED equivalence.

Maps nominal LED <-> incandescent lamp wattage
(`lampada led 9w` <-> `lampada incandescente 60w`)
over a closed declared table, swapping technology
and wattage together. Wrapper only: nothing here is
wired into the default search path, and the AND search
is never modified. Rescue is additive, capped and
annotated, and fires only when the AND result is empty.
See docs/LAMP_LED_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: the only pairs this slice knows.
LED_TO_INCANDESCENT = {5: 40, 7: 50, 9: 60, 12: 75,
                       15: 100, 20: 150}
INCANDESCENT_TO_LED = {v: k for k, v in
                       LED_TO_INCANDESCENT.items()}

CONTEXT = frozenset({"lampada", "lampadas"})
_LED = frozenset({"led"})
_INCANDESCENT = frozenset({"incandescente", "incandescentes"})
_UNITS = frozenset({"w", "watt", "watts"})

# Senses that must never be read as lamp equivalence:
# engine/appliance wattage, other lamp technologies,
# electronics, specialty lamps.
GUARDS = frozenset(
    {"motor", "carro", "moto", "chuveiro", "aquecedor",
     "forno", "microondas", "geladeira", "fluorescente",
     "halogena", "neon", "vapor", "sodio", "mercurio",
     "tv", "monitor", "celular", "fonte", "carregador",
     "aquario", "grow", "uv", "infravermelho"}
)

_TOKEN = re.compile(r"[a-z]+[0-9]+|[0-9]+[a-z]+|[a-z]+|[0-9]+")
_WATT = re.compile(r"^([0-9]+)w$")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed
                   if not unicodedata.combining(c))


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-spelling query, or None to refuse.

    Refuses (no snap, ever): missing mandatory context,
    guard senses, off-table/decimal wattage,
    technology/wattage mismatch, more than one wattage
    or technology token, leftover digits, spelled-out
    wattage, and anything without exactly one wattage.
    """
    if not isinstance(query, str):
        return None
    folded = _fold(query)
    tokens = _TOKEN.findall(folded)
    if not tokens:
        return None
    if re.search(r"[0-9][.,][0-9]", folded):
        return None  # decimals are not wattages here
    if set(tokens) & GUARDS:
        return None

    tech = [i for i, t in enumerate(tokens)
            if t in _LED | _INCANDESCENT]
    if len(tech) != 1:
        return None
    tech_idx = tech[0]
    is_led = tokens[tech_idx] in _LED

    spans = []  # (start_idx, end_idx_exclusive, watts)
    i = 0
    while i < len(tokens):
        if i == tech_idx:
            i += 1
            continue
        tok = tokens[i]
        match = _WATT.match(tok)
        if match:
            spans.append((i, i + 1, int(match.group(1))))
            i += 1
        elif tok.isdigit() and i + 1 < len(tokens) \
                and tokens[i + 1] in _UNITS:
            spans.append((i, i + 2, int(tok)))
            i += 2
        elif tok == "de" and i + 2 < len(tokens) \
                and tokens[i + 1].isdigit() \
                and tokens[i + 2] in _UNITS:
            spans.append((i, i + 3, int(tokens[i + 1])))
            i += 3
        elif any(c.isdigit() for c in tok):
            return None  # leftover digit: qty/voltage/socket
        else:
            i += 1
    if len(spans) != 1:
        return None
    start, end, watts = spans[0]

    table = LED_TO_INCANDESCENT if is_led \
        else INCANDESCENT_TO_LED
    if watts not in table:
        return None  # off-table/mismatch: refuse, never snap
    new_watts = table[watts]
    new_tech = "incandescente" if is_led else "led"

    consumed = set(range(start, end)) | {tech_idx}
    outside = [t for j, t in enumerate(tokens)
               if j not in consumed]
    if not (set(outside) & CONTEXT):
        return None  # mandatory context outside the span
    if set(outside) & _UNITS:
        return None  # stray unit not attached to wattage

    out = []
    for j, tok in enumerate(tokens):
        if j == tech_idx:
            out.append(new_tech)
        elif j == start:
            out.append("%dw" % new_watts)
        elif start < j < end:
            continue
        else:
            out.append(tok)
    return " ".join(out)


def search_with_lamp_led_rescue(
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
    `lamp_led_equivalence=True` and `transformed_query`.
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
        entry["lamp_led_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
