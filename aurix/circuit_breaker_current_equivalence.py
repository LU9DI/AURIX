"""Opt-in/shadow PT-BR circuit breaker current equivalence.

Maps breaker rated-current code naming (`disjuntor 20a`)
to spelled naming (`disjuntor vinte amperes`) and back
over a closed declared table of 8 rows. Naming
shorthand only; no trip-curve, breaking-capacity,
wiring, safety or product claim. Wrapper only: nothing
wired into default search, AND never modified. Rescue
additive, capped, annotated, only on empty AND. See
docs/CIRCUIT_BREAKER_CURRENT_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'10a': 'dez amperes', '16a': 'dezesseis amperes', '20a': 'vinte amperes', '25a': 'vinte e cinco amperes', '32a': 'trinta e dois amperes', '40a': 'quarenta amperes', '50a': 'cinquenta amperes', '63a': 'sessenta e tres amperes'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
_NUMBER_WORDS = frozenset({'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'disjuntor', 'disjuntores', 'din', 'unipolar', 'bipolar', 'tripolar'})
GUARDS = frozenset({'preco', 'desconto', 'telefone', 'celular', 'tomada', 'bateria', 'carregador', 'fusivel', 'rele'})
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
            hit = None
            for n in (4, 3, 2):
                phrase = ' '.join(tokens[i:i + n])
                if phrase in SPELLED_TO_CODE:
                    hit = (n, SPELLED_TO_CODE[phrase])
                    break
            if hit is None:
                return None
            spans.append((i, i + hit[0], [hit[1]]))
            i += hit[0]
            continue
        if any((c.isdigit() for c in t)):
            return None
        if t in ('amperes', 'ampere', 'a'):
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_circuit_breaker_current_rescue(search_fn, query, limit=10):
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
        e['circuit_breaker_current_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
