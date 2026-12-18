"""Opt-in/shadow PT-BR basketball position equivalence.

Maps position-number naming (`basquete posicao 1`) to
position-name naming (`basquete posicao armador`) and
back over a closed declared table of 5 rows. Naming
only; no claim about a specific player, team, height
or role beyond the conventional position label.
Wrapper only: nothing wired into default search,
AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/BASKETBALL_POSITION_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
NUMBER_TO_NAME = {'1': 'armador', '2': 'ala armador', '3': 'ala', '4': 'ala pivo', '5': 'pivo'}
NAME_TO_NUMBER = {v: k for k, v in NUMBER_TO_NAME.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'mil'})
EXCLUDED = frozenset({'armadores', 'alas', 'pivos', 'centro', 'guard', 'forward', 'center', 'point', 'shooting', 'small', 'power', 'sexto', 'homem', 'titular', 'reserva', 'banco'})
CONTEXT = frozenset({'basquete', 'posicao', 'quadra'})
GUARDS = frozenset({'futebol', 'volei', 'handebol', 'camisa', 'preco', 'comprar', 'venda', 'loja', 'promocao', 'tenis', 'salario', 'contrato', 'aposta'})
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
            if t not in NUMBER_TO_NAME:
                return None
            spans.append((i, i + 1, NUMBER_TO_NAME[t].split()))
            i += 1
            continue
        if t == 'ala' and i + 1 < len(tokens) and (tokens[i + 1] in ('armador', 'pivo')):
            name = 'ala ' + tokens[i + 1]
            spans.append((i, i + 2, [NAME_TO_NUMBER[name]]))
            i += 2
            continue
        if t in NAME_TO_NUMBER:
            spans.append((i, i + 1, [NAME_TO_NUMBER[t]]))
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

def search_with_basketball_position_rescue(search_fn, query, limit=10):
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
        e['basketball_position_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
