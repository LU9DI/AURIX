"""Opt-in/shadow PT-BR Torx tip equivalence.

Maps tip size code naming (`chave t25`) to spelled
naming (`chave torx vinte e cinco`) and back over a
closed declared table of 8 rows. Naming shorthand
only; no compatibility, torque, quality, safety or
product claim. Wrapper only: nothing wired into
default search, AND never modified. Rescue additive,
capped, annotated, only on empty AND. See
docs/TORX_TIP_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'t10': 'torx dez', 't15': 'torx quinze', 't20': 'torx vinte', 't25': 'torx vinte e cinco', 't27': 'torx vinte e sete', 't30': 'torx trinta', 't40': 'torx quarenta', 't50': 'torx cinquenta'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'chave', 'chaves', 'parafuso', 'parafusos', 'parafusadeira', 'parafusadeiras', 'ponta', 'pontas', 'bit', 'bits'})
GUARDS = frozenset({'preco', 'desconto', 'telefone', 'celular', 'camisa', 'camiseta', 'calca', 'roupa', 'tenis', 'sapato'})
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
        if t == 'torx':
            matched = None
            for n in (4, 3, 2):
                phrase = ' '.join(tokens[i:i + n])
                if phrase in SPELLED_TO_CODE:
                    matched = (n, phrase)
                    break
            if matched is None:
                return None
            n, phrase = matched
            spans.append((i, i + n, [SPELLED_TO_CODE[phrase]]))
            i += n
            continue
        if t in _NUMBER_WORDS:
            return None
        if any((c.isdigit() for c in t)):
            return None
        if t == 't':
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_torx_tip_rescue(search_fn, query, limit=10):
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
        e['torx_tip_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
