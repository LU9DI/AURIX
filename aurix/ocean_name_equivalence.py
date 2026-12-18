"""Opt-in/shadow PT-BR <-> EN ocean naming.

Maps ocean naming (`oceano atlantico` <-> `oceano atlantic`)
over a closed declared table of 5 pairs. Naming only.
Wrapper only: nothing wired into default search, AND never
modified. Rescue additive, capped, annotated, only on
empty AND. See docs/OCEAN_NAME_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
PT_TO_EN = {'atlantico': 'atlantic', 'pacifico': 'pacific', 'indico': 'indian', 'artico': 'arctic', 'antartico': 'antarctic'}
EN_TO_PT = {v: k for k, v in PT_TO_EN.items()}
CONTEXT = frozenset({'oceano', 'ocean', 'mar', 'sea', 'aguas', 'waters', 'costa', 'coast', 'litoral', 'corrente', 'current', 'navegacao', 'navigation', 'profundidade', 'depth', 'maritimo'})
GUARDS = frozenset({'indiano', 'india', 'hindu', 'lingua', 'cultura', 'nativo', 'tribo', 'calmo', 'tranquilo', 'pacifista', 'protesto', 'hotel', 'empresa', 'companhia', 'aerea', 'marca', 'austral', 'meridional', 'southern', 'antartida', 'antarctica', 'continente', 'continent', 'atlantida', 'atlantis'})
_TOKEN = re.compile('[a-z]+|[0-9]+')

def _fold(t):
    d = unicodedata.normalize('NFKD', t.lower())
    return ''.join((c for c in d if not unicodedata.combining(c)))

def equivalent_query(query):
    if not isinstance(query, str):
        return None
    tokens = _TOKEN.findall(_fold(query))
    if not tokens:
        return None
    if any((t.isdigit() for t in tokens)):
        return None
    if set(tokens) & GUARDS:
        return None
    spans = []
    for i, tok in enumerate(tokens):
        if tok in PT_TO_EN:
            spans.append((i, PT_TO_EN[tok]))
        elif tok in EN_TO_PT:
            spans.append((i, EN_TO_PT[tok]))
    if len(spans) != 1:
        return None
    s, r = spans[0]
    if not set(tokens[:s] + tokens[s + 1:]) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + [r] + tokens[s + 1:])

def search_with_ocean_name_rescue(search_fn, query, limit=10):
    results = search_fn(query, limit)
    if results:
        return results
    cap = limit * 3 // 10
    if cap <= 0:
        return results
    tr = equivalent_query(query)
    if tr is None:
        return results
    rescued = search_fn(tr, cap)[:cap]
    out = []
    for item in rescued:
        e = dict(item) if isinstance(item, dict) else {'result': item}
        e['ocean_name_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
