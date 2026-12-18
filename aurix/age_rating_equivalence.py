"""Opt-in/shadow PT-BR age-rating equivalence.

Maps classificacao indicativa code naming (`filme
classificacao 12`) to spelled naming (`filme
classificacao doze anos`) and back over a closed
declared table of 6 rows. Naming shorthand only.
Wrapper only: nothing wired into default search, AND
never modified. Rescue additive, capped, annotated,
only on empty AND. See docs/AGE_RATING_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'l': 'livre', '10': 'dez anos', '12': 'doze anos', '14': 'quatorze anos', '16': 'dezesseis anos', '18': 'dezoito anos'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
SPELLED_TO_CODE['catorze anos'] = '14'
NUMBER_WORDS = frozenset({'dez', 'doze', 'quatorze', 'catorze', 'dezesseis', 'dezoito'})
CONTEXT = frozenset({'classificacao', 'indicativa', 'filme', 'serie', 'cinema', 'streaming', 'audiovisual', 'exibicao', 'tela', 'catalogo'})
GUARDS = frozenset({'concurso', 'vestibular', 'campeonato', 'futebol', 'tabela', 'exame', 'nota', 'ingresso', 'bilheteria', 'comprar', 'preco', 'aniversario', 'idade', 'escola', 'emprego', 'livres'})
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
        if t in NUMBER_WORDS:
            if i + 1 >= len(tokens) or tokens[i + 1] != 'anos':
                return None
            phrase = t + ' anos'
            if phrase not in SPELLED_TO_CODE:
                return None
            spans.append((i, i + 2, [SPELLED_TO_CODE[phrase]]))
            i += 2
            continue
        if t == 'anos':
            return None
        if t == 'livre':
            spans.append((i, i + 1, ['l']))
            i += 1
            continue
        if t == 'l' or t.isdigit():
            if t not in CODE_TO_SPELLED:
                return None
            spans.append((i, i + 1, CODE_TO_SPELLED[t].split()))
            i += 1
            continue
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_age_rating_rescue(search_fn, query, limit=10):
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
        e['age_rating_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
