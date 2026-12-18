"""Opt-in/shadow PT-BR pizza diameter equivalence.

Maps diameter code naming (`pizza 35 cm`) to spelled
naming (`pizza trinta e cinco centimetros`) and back
over a closed declared table of 6 rows. Naming
shorthand only; no size-name or product claim.
Wrapper only: nothing wired into default search, AND
never modified. Rescue additive, capped, annotated,
only on empty AND. See
docs/PIZZA_DIAMETER_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'20': 'vinte', '25': 'vinte e cinco', '30': 'trinta', '35': 'trinta e cinco', '40': 'quarenta', '45': 'quarenta e cinco'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
_SPELLED_PHRASES = sorted(SPELLED_TO_CODE, key=lambda p: -len(p.split()))
_NUMBER_WORDS = frozenset((w for p in SPELLED_TO_CODE for w in p.split() if w != 'e'))
CONTEXT = frozenset({'pizza', 'pizzaria', 'forno'})
GUARDS = frozenset({'tela', 'tv', 'monitor', 'foto', 'roupa', 'camisa', 'colchao', 'cama', 'sapato', 'cano', 'tubo', 'parafuso', 'bicicleta', 'aro', 'pneu', 'preco', 'desconto'})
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
        if t.isdigit():
            if t not in CODE_TO_SPELLED:
                return None
            if i + 1 >= len(tokens) or tokens[i + 1] != 'cm':
                return None
            spans.append((i, i + 2, CODE_TO_SPELLED[t].split() + ['centimetros']))
            i += 2
            continue
        if t in _NUMBER_WORDS:
            matched = None
            for phrase in _SPELLED_PHRASES:
                words = phrase.split()
                if tokens[i:i + len(words)] == words and i + len(words) < len(tokens) and (tokens[i + len(words)] == 'centimetros'):
                    matched = (phrase, len(words))
                    break
            if matched is None:
                return None
            phrase, n = matched
            spans.append((i, i + n + 1, [SPELLED_TO_CODE[phrase], 'cm']))
            i += n + 1
            continue
        if t in ('cm', 'centimetro', 'centimetros'):
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_pizza_diameter_rescue(search_fn, query, limit=10):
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
        e['pizza_diameter_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
