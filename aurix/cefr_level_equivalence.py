"""Opt-in/shadow PT-BR CEFR level equivalence.

Maps description naming (`ingles cefr
intermediario`) to code naming (`ingles cefr b1`)
and back over a closed declared table of 6 rows.
Naming shorthand only; no proficiency/exam/course
claim. Wrapper only: nothing wired into default
search, AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/CEFR_LEVEL_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
NAME_TO_CODE = {'iniciante': 'a1', 'elementar': 'a2', 'intermediario': 'b1', 'intermediario avancado': 'b2', 'avancado': 'c1', 'proficiencia': 'c2'}
CODE_TO_NAME = {v: k for k, v in NAME_TO_CODE.items()}
_NAMES = sorted(NAME_TO_CODE, key=lambda n: -len(n.split()))
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'cefr'})
GUARDS = frozenset({'preco', 'desconto', 'comprar', 'venda', 'loja', 'matricula', 'mensalidade', 'promocao'})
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
        matched = False
        for name in _NAMES:
            parts = name.split()
            if tokens[i:i + len(parts)] == parts:
                spans.append((i, i + len(parts), [NAME_TO_CODE[name]]))
                i += len(parts)
                matched = True
                break
        if matched:
            continue
        t = tokens[i]
        if t in CODE_TO_NAME:
            spans.append((i, i + 1, CODE_TO_NAME[t].split()))
            i += 1
            continue
        if t in _NUMBER_WORDS:
            return None
        if any((c.isdigit() for c in t)):
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_cefr_level_rescue(search_fn, query, limit=10):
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
        e['cefr_level_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
