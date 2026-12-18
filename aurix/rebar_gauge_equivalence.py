"""Opt-in/shadow PT-BR rebar gauge equivalence.

Maps metric mm naming (`vergalhao 10 mm`) to inch-
fraction trade naming (`vergalhao 3/8 polegada`) and
back over a closed declared table of 7 rows. Naming
shorthand only; no structural/strength/safety/product
claim. Wrapper only: nothing wired into default
search, AND never modified. Rescue additive, capped,
annotated, only on empty AND. See
docs/REBAR_GAUGE_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
MM_TO_FRACTION = {'6,3': '1/4', '8': '5/16', '10': '3/8', '12,5': '1/2', '16': '5/8', '20': '3/4', '25': '1'}
FRACTION_TO_MM = {v: k for k, v in MM_TO_FRACTION.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'vergalhao', 'vergalhoes', 'ferro', 'ferros', 'barra', 'barras', 'aco', 'armadura', 'ferragem'})
GUARDS = frozenset({'preco', 'desconto', 'telefone', 'celular', 'camisa', 'camiseta', 'calca', 'roupa', 'tenis', 'sapato', 'cano', 'tubo', 'pvc', 'madeira', 'parafuso'})
_UNITS = frozenset({'polegada', 'polegadas', 'pol'})
_TOKEN = re.compile('\\d+/\\d+|\\d+(?:[.,]\\d+)?(?:mm)?|[a-z]+')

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
        if '/' in t or (t == '1' and i + 1 < len(tokens) and (tokens[i + 1] in _UNITS)):
            if t not in FRACTION_TO_MM:
                return None
            if i + 1 >= len(tokens) or tokens[i + 1] not in _UNITS:
                return None
            spans.append((i, i + 2, [FRACTION_TO_MM[t], 'mm']))
            i += 2
            continue
        num = None
        width = 0
        if t.endswith('mm') and t[:-2].replace(',', '.').replace('.', '').isdigit():
            num = t[:-2].replace('.', ',')
            width = 1
        elif t[0].isdigit() and i + 1 < len(tokens) and (tokens[i + 1] == 'mm'):
            num = t.replace('.', ',')
            width = 2
        if num is not None:
            if num not in MM_TO_FRACTION:
                return None
            spans.append((i, i + width, [MM_TO_FRACTION[num], 'polegada']))
            i += width
            continue
        if t in _NUMBER_WORDS:
            return None
        if any((c.isdigit() for c in t)):
            return None
        if t in _UNITS or t == 'mm':
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_rebar_gauge_rescue(search_fn, query, limit=10):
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
        e['rebar_gauge_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
