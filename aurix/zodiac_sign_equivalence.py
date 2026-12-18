"""Opt-in/shadow PT-BR <-> EN western zodiac sign naming.

Maps sign naming (`horoscopo touro` <-> `horoscopo
taurus`) over a closed declared table of the 9 signs
whose folded token differs between languages. Naming
only: no astrological claim, date range or prediction
semantics. Wrapper only: nothing here is wired into the
default search path, and the AND search is never
modified. Rescue is additive, capped and annotated, and
fires only when the AND result is empty. See
docs/ZODIAC_SIGN_EQUIVALENCE.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

# Closed declared table: canonical PT <-> EN, 9 signs.
# aries/cancer/libra fold identically in both languages
# and are deliberately excluded (guarded, see GUARDS).
PT_TO_EN = {
    "touro": "taurus",
    "gemeos": "gemini",
    "leao": "leo",
    "virgem": "virgo",
    "escorpiao": "scorpio",
    "sagitario": "sagittarius",
    "capricornio": "capricorn",
    "aquario": "aquarius",
    "peixes": "pisces",
}
EN_TO_PT = {v: k for k, v in PT_TO_EN.items()}

# Accepted variants -> canonical sign, PT side only.
_PT_VARIANTS = {
    "touros": "touro",
    "leoes": "leao",
    "virgens": "virgem",
    "escorpioes": "escorpiao",
    "sagitarios": "sagitario",
    "capricornios": "capricornio",
    "aquarios": "aquario",
}

_PT_SIGNS = {**{s: s for s in PT_TO_EN}, **_PT_VARIANTS}
_EN_SIGNS = {s: s for s in EN_TO_PT}

CONTEXT = frozenset({
    "horoscopo", "astrologia", "zodiaco", "signo",
    "signos", "horoscope", "astrology", "zodiac",
    "astrologo", "astrologer", "astral", "ascendente",
    "ascendant",
})

# Senses that must never be read as a zodiac sign: bull,
# lion, fish/food, fish tank, twins, religious virgem,
# scorpion animal, disease/weight senses of the excluded
# identical-token signs, Chinese zodiac, 13th sign.
GUARDS = frozenset({
    "fazenda", "rodeio", "boi",
    "safari", "zoologico",
    "receita", "pesca", "pescaria",
    "vidro", "filtro",
    "irmaos", "maria", "religiao",
    "veneno", "picada",
    "doenca", "tumor", "oncologia",
    "balanca", "quilo", "peso",
    "chines", "chinese", "lunar",
    "ofiuco", "ophiuchus",
    "aries", "cancer", "libra",
})

_TOKEN = re.compile(r"[a-z]+|[0-9]+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed
                   if not unicodedata.combining(c))


def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-naming query, or None to refuse.

    Refuses (no snap, ever): missing mandatory astrology
    context, guard senses, off-table/excluded signs, more
    than one sign token (PT+EN together included), any
    digit (dates/year predictions not modelled).
    """
    if not isinstance(query, str):
        return None
    tokens = _TOKEN.findall(_fold(query))
    if not tokens:
        return None
    if any(t.isdigit() for t in tokens):
        return None  # dates / year predictions not modelled
    if set(tokens) & GUARDS:
        return None

    spans = []  # (start, replacement token)
    for i, tok in enumerate(tokens):
        if tok in _PT_SIGNS:
            spans.append((i, PT_TO_EN[_PT_SIGNS[tok]]))
        elif tok in _EN_SIGNS:
            spans.append((i, EN_TO_PT[_EN_SIGNS[tok]]))
    if len(spans) != 1:
        return None
    start, replacement = spans[0]

    outside = tokens[:start] + tokens[start + 1:]
    if not (set(outside) & CONTEXT):
        return None  # mandatory context outside the span

    return " ".join(tokens[:start] + [replacement]
                    + tokens[start + 1:])


def search_with_zodiac_sign_rescue(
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
    `zodiac_sign_equivalence=True` and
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
        entry["zodiac_sign_equivalence"] = True
        entry["transformed_query"] = transformed
        annotated.append(entry)
    return annotated
