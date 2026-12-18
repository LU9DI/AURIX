"""Opt-in/shadow PT-BR engine oil viscosity equivalence.

Maps SAE viscosity grade code naming (`oleo motor 5w30`)
to spelled naming (`oleo motor cinco w trinta`) and back
over a closed declared table of 8 rows. Naming
shorthand only; no specification, approval, engine
compatibility, interval, safety or product claim.
Wrapper only: nothing wired into default search, AND
never modified. Rescue additive, capped, annotated,
only on empty AND. See
docs/ENGINE_OIL_VISCOSITY_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'0w20': 'zero w vinte', '5w20': 'cinco w vinte', '5w30': 'cinco w trinta', '5w40': 'cinco w quarenta', '10w30': 'dez w trinta', '10w40': 'dez w quarenta', '15w40': 'quinze w quarenta', '20w50': 'vinte w cinquenta'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'oleo', 'oleos', 'motor', 'motores', 'lubrificante', 'lubrificantes', 'sintetico', 'semissintetico'})
GUARDS = frozenset({'preco', 'desconto', 'telefone', 'celular', 'cozinha', 'azeite', 'cabelo', 'pele', 'shampoo', 'combustivel'})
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
            phrase = ' '.join(tokens[i:i + 3])
            if phrase not in SPELLED_TO_CODE:
                return None
            spans.append((i, i + 3, [SPELLED_TO_CODE[phrase]]))
            i += 3
            continue
        if any((c.isdigit() for c in t)):
            return None
        if t == 'w':
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_engine_oil_viscosity_rescue(search_fn, query, limit=10):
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
        e['engine_oil_viscosity_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
