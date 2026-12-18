"""Opt-in/shadow PT-BR blood-type (ABO/Rh) equivalence.

Maps extenso naming (`sangue o positivo`) to symbol
(`sangue o+`) and back over a closed declared table of
8 rows. Naming only. Wrapper only: nothing wired into
default search, AND never modified. Rescue additive,
capped, annotated, only on empty AND. See
docs/BLOOD_TYPE_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
WORD_TO_SYMBOL = {('a', 'positivo'): 'a+', ('a', 'negativo'): 'a-', ('b', 'positivo'): 'b+', ('b', 'negativo'): 'b-', ('ab', 'positivo'): 'ab+', ('ab', 'negativo'): 'ab-', ('o', 'positivo'): 'o+', ('o', 'negativo'): 'o-'}
SYMBOL_TO_WORD = {v: k for k, v in WORD_TO_SYMBOL.items()}
CONTEXT = frozenset({'sangue', 'sanguineo', 'sanguinea', 'tipo', 'grupo', 'rh', 'fator', 'doacao', 'doador', 'doadora', 'hemocentro', 'transfusao', 'bolsa', 'compatibilidade', 'compativel'})
GUARDS = frozenset({'nota', 'prova', 'escola', 'boletim', 'gravidez', 'covid', 'teste', 'bateria', 'pilha', 'polo', 'terminal', 'saldo', 'pensamento', 'atitude'})
_TOKEN = re.compile('(?<![a-z])(?:ab|a|b|o)[+-](?![a-z0-9])|[a-z]+|[0-9]+')

def _fold(t):
    d = unicodedata.normalize('NFKD', t.lower())
    return ''.join((c for c in d if not unicodedata.combining(c)))

def equivalent_query(query):
    if not isinstance(query, str):
        return None
    folded = _fold(query)
    if '++' in folded or '+-' in folded or '-+' in folded:
        return None
    tokens = _TOKEN.findall(folded)
    if not tokens:
        return None
    if any((t.isdigit() for t in tokens)):
        return None
    if set(tokens) & GUARDS:
        return None
    spans = []
    i = 0
    while i < len(tokens):
        if i + 1 < len(tokens) and (tokens[i], tokens[i + 1]) in WORD_TO_SYMBOL:
            spans.append((i, i + 2, [WORD_TO_SYMBOL[tokens[i], tokens[i + 1]]]))
            i += 2
            continue
        if tokens[i] in SYMBOL_TO_WORD:
            spans.append((i, i + 1, list(SYMBOL_TO_WORD[tokens[i]])))
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if 'positivo' in outside or 'negativo' in outside:
        return None
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_blood_type_rescue(search_fn, query, limit=10):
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
        e['blood_type_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
