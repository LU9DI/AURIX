"""Opt-in/shadow PT-BR selective-collection colour
equivalence.

Maps bin colour naming (`coleta seletiva azul`) to
material naming (`coleta seletiva papel`) and back
over a closed declared table of 10 rows. Naming
shorthand only; no disposal-route claim.
Wrapper only: nothing wired into default search,
AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/SELECTIVE_COLLECTION_COLOR_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
COLOR_TO_MATERIAL = {'azul': 'papel', 'vermelho': 'plastico', 'verde': 'vidro', 'amarelo': 'metal', 'marrom': 'organico', 'preto': 'madeira', 'laranja': 'perigoso', 'branco': 'saude', 'roxo': 'radioativo', 'cinza': 'geral'}
MATERIAL_TO_COLOR = {v: k for k, v in COLOR_TO_MATERIAL.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
EXCLUDED = frozenset({'papelao', 'organicos', 'perigosos', 'radioativos', 'reciclavel', 'ambulatorial', 'contaminado', 'vermelha', 'amarela', 'branca', 'roxa', 'preta'})
CONTEXT = frozenset({'coleta', 'seletiva', 'lixeira', 'reciclagem'})
GUARDS = frozenset({'preco', 'desconto', 'comprar', 'venda', 'loja', 'tinta', 'parede', 'vestido', 'carro', 'camiseta'})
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
        if t in COLOR_TO_MATERIAL:
            spans.append((i, i + 1, [COLOR_TO_MATERIAL[t]]))
            i += 1
            continue
        if t in MATERIAL_TO_COLOR:
            spans.append((i, i + 1, [MATERIAL_TO_COLOR[t]]))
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

def search_with_selective_collection_rescue(search_fn, query, limit=10):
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
        e['selective_collection_color_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
