"""Opt-in/shadow PT-BR sunscreen FPS equivalence.

Maps FPS code naming (`protetor solar fps 30`) to
spelled naming (`protetor solar fator trinta`) and
back over a closed declared table of 6 rows. Naming
shorthand only. Wrapper only: nothing wired into
default search, AND never modified. Rescue additive,
capped, annotated, only on empty AND. See
docs/SUNSCREEN_FPS_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'15': 'quinze', '30': 'trinta', '50': 'cinquenta', '60': 'sessenta', '70': 'setenta', '100': 'cem'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
CONTEXT = frozenset({'protetor', 'solar', 'filtro', 'pele', 'bronzeador', 'uv', 'uva', 'uvb'})
GUARDS = frozenset({'video', 'jogo', 'monitor', 'tela', 'camera', 'quadros', 'temperatura', 'grau', 'graus', 'desconto', 'preco', 'comprar', 'aniversario', 'idade'})
_TOKEN = re.compile('[a-z0-9]+')

def _fold(t):
    d = unicodedata.normalize('NFKD', t.lower())
    return ''.join((c for c in d if not unicodedata.combining(c)))

def equivalent_query(query):
    if not isinstance(query, str):
        return None
    tokens = _TOKEN.findall(_fold(query))
    if not tokens:
        return None
    if set(tokens) & GUARDS:
        return None
    spans = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == 'fps':
            if i + 1 >= len(tokens) or tokens[i + 1] not in CODE_TO_SPELLED:
                return None
            spans.append((i, i + 2, ['fator', CODE_TO_SPELLED[tokens[i + 1]]]))
            i += 2
            continue
        if t == 'fator':
            if i + 1 >= len(tokens) or tokens[i + 1] not in SPELLED_TO_CODE:
                return None
            spans.append((i, i + 2, ['fps', SPELLED_TO_CODE[tokens[i + 1]]]))
            i += 2
            continue
        if t.isdigit() or t in SPELLED_TO_CODE:
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_sunscreen_fps_rescue(search_fn, query, limit=10):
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
        e['sunscreen_fps_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
