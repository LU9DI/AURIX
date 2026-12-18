"""Opt-in/shadow PT-BR polygon sides equivalence.

Maps side-count naming (`poligono 5 lados`) to name
naming (`poligono pentagono`) and back over a closed
declared table of 8 rows. Naming only; no claim
about regularity or specific subtypes.
Wrapper only: nothing wired into default search,
AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/POLYGON_SIDES_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
SIDES_TO_NAME = {'3': 'triangulo', '4': 'quadrilatero', '5': 'pentagono', '6': 'hexagono', '7': 'heptagono', '8': 'octogono', '9': 'eneagono', '10': 'decagono'}
NAME_TO_SIDES = {v: k for k, v in SIDES_TO_NAME.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
EXCLUDED = frozenset({'quadrado', 'retangulo', 'losango', 'trapezio', 'circulo', 'lado', 'vertice', 'vertices', 'angulo', 'angulos', 'triangulos', 'quadrilateros', 'pentagonos', 'hexagonos', 'heptagonos', 'octogonos', 'eneagonos', 'decagonos'})
CONTEXT = frozenset({'poligono', 'figura', 'geometria'})
GUARDS = frozenset({'preco', 'desconto', 'comprar', 'venda', 'loja', 'promocao', 'placa', 'sinalizacao', 'eua', 'washington', 'predio'})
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
    if set(tokens) & EXCLUDED:
        return None
    spans = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.isdigit():
            if i + 1 >= len(tokens) or tokens[i + 1] != 'lados':
                return None
            if t not in SIDES_TO_NAME:
                return None
            spans.append((i, i + 2, [SIDES_TO_NAME[t]]))
            i += 2
            continue
        if t == 'lados':
            return None
        if t in NAME_TO_SIDES:
            spans.append((i, i + 1, [NAME_TO_SIDES[t], 'lados']))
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

def search_with_polygon_sides_rescue(search_fn, query, limit=10):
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
        e['polygon_sides_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
