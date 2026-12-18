"""Opt-in/shadow PT-BR foam density equivalence.

Maps density code naming (`espuma d33`) to spelled
naming (`espuma densidade trinta e tres`) and back
over a closed declared table of 7 rows. Naming
shorthand only; no firmness/quality/product claim.
Wrapper only: nothing wired into default search, AND
never modified. Rescue additive, capped, annotated,
only on empty AND. See
docs/FOAM_DENSITY_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'20': 'vinte', '23': 'vinte e tres', '26': 'vinte e seis', '28': 'vinte e oito', '33': 'trinta e tres', '40': 'quarenta', '45': 'quarenta e cinco'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
_SPELLED_PHRASES = sorted(SPELLED_TO_CODE, key=lambda p: -len(p.split()))
_NUMBER_WORDS = frozenset((w for p in SPELLED_TO_CODE for w in p.split() if w != 'e'))
CONTEXT = frozenset({'espuma', 'colchao', 'travesseiro', 'sofa', 'estofado'})
GUARDS = frozenset({'vitamina', 'suplemento', 'exame', 'sangue', 'calcio', 'preco', 'desconto'})
_TOKEN = re.compile('[a-z0-9]+')
_CODE = re.compile('^d([0-9]+)$')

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
        m = _CODE.match(t)
        if m:
            if m.group(1) not in CODE_TO_SPELLED:
                return None
            spans.append((i, i + 1, ['densidade'] + CODE_TO_SPELLED[m.group(1)].split()))
            i += 1
            continue
        if t == 'densidade':
            matched = None
            for phrase in _SPELLED_PHRASES:
                words = phrase.split()
                if tokens[i + 1:i + 1 + len(words)] == words:
                    matched = (phrase, len(words))
                    break
            if matched is None:
                return None
            phrase, n = matched
            spans.append((i, i + 1 + n, ['d' + SPELLED_TO_CODE[phrase]]))
            i += 1 + n
            continue
        if any((c.isdigit() for c in t)):
            return None
        if t in _NUMBER_WORDS:
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_foam_density_rescue(search_fn, query, limit=10):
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
        e['foam_density_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
