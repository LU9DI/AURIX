"""Opt-in/shadow PT-BR resistor color-code equivalence.

Maps nominal value naming (`resistor 220 ohms`) to
three-band color-code naming (`resistor vermelho
vermelho marrom`) and back over a closed declared
table of 8 rows. Naming shorthand only; no tolerance/
power/circuit/safety/product claim. Wrapper only:
nothing wired into default search, AND never modified.
Rescue additive, capped, annotated, only on empty AND.
See docs/RESISTOR_COLOR_CODE_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
VALUE_TO_COLORS = {'10': ('marrom', 'preto', 'preto'), '22': ('vermelho', 'vermelho', 'preto'), '47': ('amarelo', 'violeta', 'preto'), '100': ('marrom', 'preto', 'marrom'), '220': ('vermelho', 'vermelho', 'marrom'), '330': ('laranja', 'laranja', 'marrom'), '470': ('amarelo', 'violeta', 'marrom'), '1000': ('marrom', 'preto', 'vermelho')}
COLORS_TO_VALUE = {v: k for k, v in VALUE_TO_COLORS.items()}
_COLOR_ALIAS = {'roxo': 'violeta'}
_COLOR_TOKENS = frozenset({c for row in VALUE_TO_COLORS.values() for c in row} | set(_COLOR_ALIAS))
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'resistor', 'resistores'})
GUARDS = frozenset({'preco', 'desconto', 'telefone', 'celular', 'tinta', 'roupa', 'camisa', 'camiseta', 'cabelo', 'led', 'lampada', 'disjuntor', 'fusivel', 'tomada', 'bateria', 'carregador'})
_UNITS = frozenset({'ohm', 'ohms'})
_TOKEN = re.compile('[a-z0-9]+(?:[.,][0-9]+)?')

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
        if t in _COLOR_TOKENS:
            j = i
            while j < len(tokens) and tokens[j] in _COLOR_TOKENS:
                j += 1
            if j - i != 3:
                return None
            row = tuple((_COLOR_ALIAS.get(c, c) for c in tokens[i:j]))
            if row not in COLORS_TO_VALUE:
                return None
            spans.append((i, j, [COLORS_TO_VALUE[row], 'ohms']))
            i = j
            continue
        if t[0].isdigit() and i + 1 < len(tokens) and (tokens[i + 1] in _UNITS):
            if t not in VALUE_TO_COLORS:
                return None
            spans.append((i, i + 2, list(VALUE_TO_COLORS[t])))
            i += 2
            continue
        if t in {'dourado', 'dourada', 'prateado', 'prateada'}:
            return None
        if t in _NUMBER_WORDS:
            return None
        if any((c.isdigit() for c in t)):
            return None
        if t in _UNITS:
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_resistor_color_code_rescue(search_fn, query, limit=10):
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
        e['resistor_color_code_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
