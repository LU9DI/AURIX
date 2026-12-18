"""Opt-in/shadow PT-BR fire-extinguisher class
equivalence.

Maps class-letter naming (`extintor classe b`) to
material naming (`extintor inflamaveis`) and back
over a closed declared table of 5 rows. Naming
shorthand only; no fire-safety guidance claim.
Wrapper only: nothing wired into default search,
AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/FIRE_EXTINGUISHER_CLASS_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
LETTER_TO_MATERIAL = {'a': 'solidos', 'b': 'inflamaveis', 'c': 'eletricos', 'd': 'metais', 'k': 'gorduras'}
MATERIAL_TO_LETTER = {v: k for k, v in LETTER_TO_MATERIAL.items()}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
EXCLUDED = frozenset({'solido', 'inflamavel', 'eletrico', 'metal', 'gordura', 'liquidos', 'liquido', 'gas', 'gases', 'oleo', 'oleos', 'madeira', 'papel'})
CONTEXT = frozenset({'extintor', 'incendio', 'fogo', 'combate'})
GUARDS = frozenset({'preco', 'desconto', 'comprar', 'venda', 'loja', 'promocao', 'aluguel', 'carro', 'moto', 'casa'})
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
        if t == 'classe':
            if i + 1 >= len(tokens):
                return None
            letter = tokens[i + 1]
            if letter not in LETTER_TO_MATERIAL:
                return None
            spans.append((i, i + 2, [LETTER_TO_MATERIAL[letter]]))
            i += 2
            continue
        if t in MATERIAL_TO_LETTER:
            spans.append((i, i + 1, ['classe', MATERIAL_TO_LETTER[t]]))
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

def search_with_fire_extinguisher_class_rescue(search_fn, query, limit=10):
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
        e['fire_extinguisher_class_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
