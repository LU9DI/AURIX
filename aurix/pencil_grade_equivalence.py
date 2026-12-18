"""Opt-in/shadow PT-BR pencil grade equivalence.

Maps graphite pencil grade code naming (`lapis 2b`,
`lapis hb`) to spelled naming (`lapis dois be`,
`lapis aga be`) and back over a closed declared
table of 8 rows. Naming shorthand only; no hardness,
darkness, quality or product claim. Wrapper only:
nothing wired into default search, AND never
modified. Rescue additive, capped, annotated, only
on empty AND. See docs/PENCIL_GRADE_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CODE_TO_SPELLED = {'2h': 'dois aga', 'h': 'aga', 'f': 'efe', 'hb': 'aga be', 'b': 'be', '2b': 'dois be', '4b': 'quatro be', '6b': 'seis be'}
SPELLED_TO_CODE = {v: k for k, v in CODE_TO_SPELLED.items()}
_SPELLED_PHRASES = sorted(SPELLED_TO_CODE, key=lambda p: -len(p.split()))
_SPELLED_STARTS = frozenset((p.split()[0] for p in SPELLED_TO_CODE))
_NUMBER_WORDS = frozenset({'um', 'dois', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez'})
_LETTER_NAMES = frozenset({'aga', 'be', 'ce', 'de', 'efe', 'ge', 'eme', 'ene', 'pe', 'que', 'erre', 'esse', 'te', 've', 'xis', 'ze'})
CONTEXT = frozenset({'lapis', 'grafite', 'desenho', 'esboco', 'lapiseira'})
GUARDS = frozenset({'vitamina', 'hepatite', 'suplemento', 'exame', 'sangue', 'tipo', 'preco', 'desconto'})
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
        if any((c.isdigit() for c in t)):
            return None
        if t in _SPELLED_STARTS:
            matched = None
            for phrase in _SPELLED_PHRASES:
                words = phrase.split()
                if tokens[i:i + len(words)] == words:
                    matched = (phrase, len(words))
                    break
            if matched is None:
                return None
            phrase, n = matched
            spans.append((i, i + n, [SPELLED_TO_CODE[phrase]]))
            i += n
            continue
        if t in _NUMBER_WORDS or t in _LETTER_NAMES:
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_pencil_grade_rescue(search_fn, query, limit=10):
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
        e['pencil_grade_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
