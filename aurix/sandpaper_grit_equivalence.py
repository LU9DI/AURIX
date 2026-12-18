"""Opt-in/shadow PT-BR sandpaper grit equivalence.

Maps FEPA grit spellings `lixa grao 120` / `lixa 120`
<-> `lixa p120` over a closed declared table. Wrapper
only: nothing here is wired into the default search
path, and the AND search is never modified. Rescue is
additive, capped and annotated, and fires only when the
AND result is empty. See docs/SANDPAPER_GRIT_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
from typing import Any, Callable, Optional
GRITS = frozenset({40, 60, 80, 100, 120, 150, 180, 220, 240, 320, 400, 600, 800, 1000, 1200, 1500, 2000, 2500, 3000})
CONTEXT = frozenset({'lixa', 'lixas', 'lixamento', 'abrasivo', 'abrasiva', 'abrasivos', 'abrasivas'})
GUARDS = frozenset({'ansi', 'cami', 'jis', 'japonesa', 'japones', 'micra', 'micras', 'micron', 'microns', 'mesh', 'peneira', 'unha', 'unhas', 'manicure', 'lapis', 'grafite', 'dental', 'dente', 'dentes'})
_TOKEN = re.compile('[a-z]+[0-9]+|[a-z]+|[0-9]+')
_P_FORM = re.compile('^p([0-9]+)$')
_SPAN_PREFIXES = frozenset({'grao', 'graos', 'n', 'no', 'numero', 'p'})

def _fold(text: str) -> str:
    decomposed = unicodedata.normalize('NFKD', text.lower())
    return ''.join((c for c in decomposed if not unicodedata.combining(c)))

def equivalent_query(query: str) -> Optional[str]:
    """Return the opposite-spelling query, or None to refuse.

    Refuses (no snap, ever): missing mandatory context,
    guard senses, off-table grades, more than one number,
    leftover digits, and anything without exactly one
    recognisable grit span.
    """
    if not isinstance(query, str):
        return None
    folded = _fold(query)
    tokens = _TOKEN.findall(folded)
    if not tokens:
        return None
    if re.search('[0-9][.,][0-9]', folded):
        return None
    token_set = set(tokens)
    if token_set & GUARDS:
        return None
    spans = []
    for i, tok in enumerate(tokens):
        m = _P_FORM.match(tok)
        if m:
            spans.append((i, i + 1, int(m.group(1)), True))
        elif tok.isdigit():
            start = i
            is_p = False
            if i > 0 and tokens[i - 1] in _SPAN_PREFIXES:
                start = i - 1
                is_p = tokens[i - 1] == 'p'
            spans.append((start, i + 1, int(tok), is_p))
        elif any((c.isdigit() for c in tok)):
            return None
    if len(spans) != 1:
        return None
    start, end, grade, is_p = spans[0]
    if end < len(tokens) and tokens[end] in {'grao', 'graos'}:
        end += 1
    if grade not in GRITS:
        return None
    outside = tokens[:start] + tokens[end:]
    if not set(outside) & CONTEXT:
        return None
    replacement = str(grade) if is_p else 'p%d' % grade
    return ' '.join(tokens[:start] + [replacement] + tokens[end:])

def search_with_sandpaper_grit_rescue(search_fn: Callable[[str, int], list], query: str, limit: int=10) -> list:
    """AND first, untouched; rescue only on empty AND.

    `search_fn(query, limit)` returns a list of results
    (dicts). Non-empty results are returned exactly as
    received. On empty AND, retries once with the
    equivalent spelling, capped at floor(limit*3/10),
    annotating each rescued dict with
    `sandpaper_grit_equivalence=True` and
    `transformed_query`. Non-dict results are wrapped.
    """
    results = search_fn(query, limit)
    if results:
        return results
    cap = limit * 3 // 10
    if cap <= 0:
        return results
    transformed = equivalent_query(query)
    if transformed is None:
        return results
    rescued = search_fn(transformed, cap)[:cap]
    annotated: list[Any] = []
    for item in rescued:
        entry = dict(item) if isinstance(item, dict) else {'result': item}
        entry['sandpaper_grit_equivalence'] = True
        entry['transformed_query'] = transformed
        annotated.append(entry)
    return annotated
