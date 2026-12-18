"""Opt-in/shadow PT-BR Mohs hardness equivalence.

Maps reference-mineral naming (`dureza mohs quartzo`)
to scale-number naming (`dureza mohs 7`) and back
over a closed declared table of 10 rows. Naming
shorthand only; no specimen/gem/product claim.
Wrapper only: nothing wired into default search,
AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/MOHS_HARDNESS_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
MINERAL_TO_NUMBER = {'talco': '1', 'gipsita': '2', 'calcita': '3', 'fluorita': '4', 'apatita': '5', 'ortoclasio': '6', 'quartzo': '7', 'topazio': '8', 'corindo': '9', 'diamante': '10'}
NUMBER_TO_MINERAL = {v: k for k, v in MINERAL_TO_NUMBER.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'mohs'})
GUARDS = frozenset({'preco', 'desconto', 'joia', 'joias', 'anel', 'brinco', 'colar', 'pulseira', 'pingente', 'ouro', 'prata', 'quilate', 'quilates', 'gema', 'gemas', 'comprar', 'venda', 'loja', 'cosmetico', 'unha', 'unhas', 'cabelo', 'pele', 'relogio'})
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
        if t in MINERAL_TO_NUMBER:
            spans.append((i, i + 1, [MINERAL_TO_NUMBER[t]]))
            i += 1
            continue
        if t in NUMBER_TO_MINERAL:
            spans.append((i, i + 1, [NUMBER_TO_MINERAL[t]]))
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

def search_with_mohs_hardness_rescue(search_fn, query, limit=10):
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
        e['mohs_hardness_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
