"""Opt-in/shadow PT-BR network cable category equivalence.

Maps category naming (`cabo de rede cat6`) to nominal
bandwidth naming (`cabo de rede 250 mhz`) and back over
a closed declared table of 5 rows. Naming shorthand
only; no speed/length/shielding/compliance/product
claim. Wrapper only: nothing wired into default
search, AND never modified. Rescue additive, capped,
annotated, only on empty AND.
See docs/NETWORK_CABLE_CATEGORY_EQUIVALENCE.md.
"""
from __future__ import annotations
import re
import unicodedata
CATEGORY_TO_MHZ = {'cat5e': '100', 'cat6': '250', 'cat6a': '500', 'cat7': '600', 'cat8': '2000'}
MHZ_TO_CATEGORY = {v: k for k, v in CATEGORY_TO_MHZ.items()}
_SUFFIX_TO_CATEGORY = {'5e': 'cat5e', '6': 'cat6', '6a': 'cat6a', '7': 'cat7', '8': 'cat8'}
_NUMBER_WORDS = frozenset({'zero', 'um', 'uma', 'dois', 'duas', 'tres', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze', 'quatorze', 'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa', 'cem', 'cento', 'mil'})
CONTEXT = frozenset({'cabo', 'cabos', 'ethernet', 'cabeamento'})
GUARDS = frozenset({'preco', 'desconto', 'wifi', 'roteador', 'internet', 'velocidade', 'download', 'upload', 'mbps', 'gbps', 'fibra', 'coaxial', 'hdmi', 'usb', 'antena', 'celular', 'telefone', 'radio', 'fm', 'processador', 'memoria'})
_TOKEN = re.compile('[a-z0-9]+(?:[.,][0-9]+)?')
_JOINED_MHZ = re.compile('^([0-9]+)mhz$')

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
        if t in CATEGORY_TO_MHZ:
            spans.append((i, i + 1, [CATEGORY_TO_MHZ[t], 'mhz']))
            i += 1
            continue
        if t in ('cat', 'categoria'):
            if i + 1 >= len(tokens) or tokens[i + 1] not in _SUFFIX_TO_CATEGORY:
                return None
            cat = _SUFFIX_TO_CATEGORY[tokens[i + 1]]
            spans.append((i, i + 2, [CATEGORY_TO_MHZ[cat], 'mhz']))
            i += 2
            continue
        m = _JOINED_MHZ.match(t)
        if m:
            if m.group(1) not in MHZ_TO_CATEGORY:
                return None
            spans.append((i, i + 1, [MHZ_TO_CATEGORY[m.group(1)]]))
            i += 1
            continue
        if t[0].isdigit() and i + 1 < len(tokens) and (tokens[i + 1] == 'mhz'):
            if t not in MHZ_TO_CATEGORY:
                return None
            spans.append((i, i + 2, [MHZ_TO_CATEGORY[t]]))
            i += 2
            continue
        if t in _NUMBER_WORDS:
            return None
        if any((c.isdigit() for c in t)):
            return None
        if t == 'mhz':
            return None
        i += 1
    if len(spans) != 1:
        return None
    s, e, r = spans[0]
    outside = tokens[:s] + tokens[e:]
    if not set(outside) & CONTEXT:
        return None
    return ' '.join(tokens[:s] + r + tokens[e:])

def search_with_network_cable_category_rescue(search_fn, query, limit=10):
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
        e['network_cable_category_equivalence'] = True
        e['transformed_query'] = tr
        out.append(e)
    return out
