"""Opt-in/shadow PT-BR NATO phonetic equivalence.

Maps code-word naming (`alfabeto fonetico alfa`)
to letter naming (`alfabeto fonetico a`) and back
over a closed declared table of 26 rows. Naming
shorthand only; no person/place/brand claim.
Wrapper only: nothing wired into default search,
AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/NATO_PHONETIC_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
NAME_TO_LETTER = {'alfa': 'a', 'bravo': 'b', 'charlie': 'c', 'delta': 'd', 'echo': 'e', 'foxtrot': 'f', 'golf': 'g', 'hotel': 'h', 'india': 'i', 'juliett': 'j', 'kilo': 'k', 'lima': 'l', 'mike': 'm', 'november': 'n', 'oscar': 'o', 'papa': 'p', 'quebec': 'q', 'romeo': 'r', 'sierra': 's', 'tango': 't', 'uniform': 'u', 'victor': 'v', 'whiskey': 'w', 'xray': 'x', 'yankee': 'y', 'zulu': 'z'}
LETTER_TO_NAME = {v: k for k, v in NAME_TO_LETTER.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
EXCLUDED = frozenset({'alpha', 'juliet', 'whisky', 'eco', 'ray', 'xis', 'uniforme'})
CONTEXT = frozenset({'fonetico', 'nato'})
GUARDS = frozenset({'preco', 'desconto', 'comprar', 'venda', 'loja', 'reserva', 'passagem', 'viagem', 'restaurante', 'filme', 'premio'})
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
        if t in NAME_TO_LETTER:
            spans.append((i, i + 1, [NAME_TO_LETTER[t]]))
            i += 1
            continue
        if t in LETTER_TO_NAME:
            spans.append((i, i + 1, [LETTER_TO_NAME[t]]))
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

def search_with_nato_phonetic_rescue(search_fn, query, limit=10):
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
        e['nato_phonetic_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
