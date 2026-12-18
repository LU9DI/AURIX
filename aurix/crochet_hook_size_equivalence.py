"""Opt-in/shadow PT-BR crochet hook size equivalence.

Maps crochet hook size code naming (`agulha croche
4mm`) to spelled naming (`agulha croche quatro mm`)
and back over a closed declared table of 7 rows.
Naming shorthand only; no yarn-fit, gauge, material,
ergonomics or product claim. Wrapper only: nothing
wired into default search, AND never modified. Rescue
additive, capped, annotated, only on empty AND. See
docs/CROCHET_HOOK_SIZE_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'2mm': 'dois mm', '3mm': 'tres mm', '4mm': 'quatro mm', '5mm': 'cinco mm', '6mm': 'seis mm', '7mm': 'sete mm', '8mm': 'oito mm'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
_NUMBER_WORDS = frozenset({'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze'})
CONTEXT = frozenset({'agulha', 'agulhas', 'croche'})
GUARDS = frozenset({'seringa', 'injecao', 'vacina', 'tatuagem', 'piercing', 'costura', 'preco', 'desconto', 'telefone', 'celular'})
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
        if t in CODE_TO_SPELLED:
            spans.append((i, i + 1, CODE_TO_SPELLED[t].split()))
            i += 1
            continue
        if t in _NUMBER_WORDS:
            phrase = ' '.join(tokens[i:i + 2])
            if phrase not in SPELLED_TO_CODE:
                return None
            spans.append((i, i + 2, [SPELLED_TO_CODE[phrase]]))
            i += 2
            continue
        if any((c.isdigit() for c in t)):
            return None
        if t in ('mm', 'virgula'):
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_crochet_hook_size_rescue(search_fn, query, limit=10):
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
        e['crochet_hook_size_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
