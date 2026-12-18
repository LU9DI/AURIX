"""Opt-in/shadow PT-BR CNH category equivalence.

Maps category naming (`cnh categoria b`) to vehicle
naming (`cnh automovel`) and back over a closed
declared table of 6 rows. Naming shorthand only.
Wrapper only: nothing wired into default search, AND
never modified. Rescue additive, capped, annotated,
only on empty AND. See docs/CNH_CATEGORY_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CATEGORY_TO_VEHICLE = {'acc': 'ciclomotor', 'a': 'motocicleta', 'b': 'automovel', 'c': 'caminhao', 'd': 'onibus', 'e': 'carreta'}
VEHICLE_TO_CATEGORY = {v: k for k, v in CATEGORY_TO_VEHICLE.items()}
CONTEXT = frozenset({'cnh', 'habilitacao', 'carteira', 'motorista', 'condutor', 'condutora', 'detran', 'dirigir', 'direcao', 'habilitado'})
GUARDS = frozenset({'comprar', 'compra', 'aluguel', 'alugar', 'preco', 'venda', 'vender', 'loja', 'concessionaria', 'pneu', 'capacete', 'oficina', 'mecanico', 'futebol', 'campeonato', 'filme', 'hotel'})
PLURALS = frozenset({'motocicletas', 'automoveis', 'caminhoes', 'carretas', 'ciclomotores', 'categorias'})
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
    if any((t.isdigit() for t in tokens)):
        return None
    if set(tokens) & GUARDS:
        return None
    if set(tokens) & PLURALS:
        return None
    spans = []
    i = 0
    while i < len(tokens):
        if tokens[i] == 'categoria':
            if i + 1 >= len(tokens):
                return None
            cat = tokens[i + 1]
            if cat not in CATEGORY_TO_VEHICLE:
                return None
            spans.append((i, i + 2, [CATEGORY_TO_VEHICLE[cat]]))
            i += 2
            continue
        if tokens[i] in VEHICLE_TO_CATEGORY:
            spans.append((i, i + 1, ['categoria', VEHICLE_TO_CATEGORY[tokens[i]]]))
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if 'categoria' in outside:
        return None
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_cnh_category_rescue(search_fn, query, limit=10):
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
        e['cnh_category_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
