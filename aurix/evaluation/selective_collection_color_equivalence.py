"""Synthetic gate for selective-collection colour
equivalence. Pre-registered in
docs/SELECTIVE_COLLECTION_COLOR_EQUIVALENCE.md
before first execution. Mechanism only; no holdout
reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.selective_collection_color_equivalence import COLOR_TO_MATERIAL, search_with_selective_collection_rescue
_TOKEN = re.compile('[a-z0-9]+')

def _tokens(text):
    f = unicodedata.normalize('NFKD', text.lower())
    f = ''.join((c for c in f if not unicodedata.combining(c)))
    return set(_TOKEN.findall(f))

class AndIndex:

    def __init__(self, docs):
        self.docs = {d: _tokens(t) for d, t in docs.items()}

    def search(self, query, limit=10):
        w = _tokens(query)
        if not w:
            return []
        return [{'id': d} for d in sorted(self.docs) if w <= self.docs[d]][:limit]

def _corpus(form):
    docs = {}
    for i, (color, material) in enumerate(COLOR_TO_MATERIAL.items()):
        span = color if form == 'color' else material
        docs['d%d' % i] = 'coleta seletiva lixeira reciclagem %s referencia descarte' % span
    docs['distractor-1'] = 'coleta seletiva lixeira referencia'
    docs['distractor-2'] = 'tinta parede azul preco loja'
    docs['distractor-3'] = 'salada tomate cebola'
    return docs

def _recall(r, rel):
    return 1.0 if rel in [x['id'] for x in r[:10]] else 0.0

def _sign_p(w, losses):
    n = w + losses
    if n == 0:
        return 1.0
    tail = sum((math.comb(n, k) for k in range(max(w, losses), n + 1)))
    return min(1.0, 2.0 * tail / 2 ** n)

def _direction(index, queries):
    base = rescue = only = wins = losses = 0
    lat = []
    for q, rel in queries:
        b = _recall(index.search(q, 10), rel)
        t0 = time.perf_counter()
        r = _recall(search_with_selective_collection_rescue(index.search, q, 10), rel)
        lat.append((time.perf_counter() - t0) * 1000.0)
        base += b
        rescue += r
        if b and (not r):
            only += 1
            losses += 1
        if r and (not b):
            wins += 1
    lat.sort()
    p95 = lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)]
    return {'n': len(queries), 'baseline_recall@10': base / len(queries), 'rescue_recall@10': rescue / len(queries), 'only_baseline': only, 'sign_p': _sign_p(wins, losses), 'p95_ms': p95}

def run_gate():
    color_idx = AndIndex(_corpus('color'))
    material_idx = AndIndex(_corpus('material'))
    color_q = []
    material_q = []
    for i, (color, material) in enumerate(COLOR_TO_MATERIAL.items()):
        color_q += [('coleta seletiva %s' % color, 'd%d' % i), ('lixeira %s' % color, 'd%d' % i), ('reciclagem %s' % color, 'd%d' % i)]
        material_q += [('coleta seletiva %s' % material, 'd%d' % i), ('lixeira %s' % material, 'd%d' % i), ('reciclagem %s' % material, 'd%d' % i)]
    a = _direction(material_idx, color_q)
    b = _direction(color_idx, material_q)
    correct = [('coleta seletiva azul', color_idx), ('coleta seletiva papel', material_idx), ('lixeira cinza', color_idx), ('reciclagem geral', material_idx)]
    nonsense = [('coleta seletiva xyz', material_idx), ('xyz abc', color_idx), ('coleta seletiva', material_idx), ('', color_idx)]
    guard = [('azul', material_idx), ('papel', color_idx), ('descarte azul', material_idx), ('descarte papel', color_idx), ('coleta seletiva papelao', color_idx), ('coleta seletiva organicos', color_idx), ('coleta seletiva vermelha', material_idx), ('lixeira branca', material_idx), ('coleta seletiva rosa', material_idx), ('coleta seletiva bege', material_idx), ('coleta seletiva 1', color_idx), ('coleta seletiva um', color_idx), ('coleta seletiva azul verde', material_idx), ('coleta seletiva azul papel', material_idx), ('lixeira azul tinta', material_idx), ('preco coleta seletiva papel', color_idx), ('coleta seletiva verde parede', material_idx), ('vestido lixeira vermelho', material_idx), ('coleta seletiva vidro loja', color_idx), ('camiseta reciclagem amarelo', material_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_selective_collection_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'color_to_material': a, 'material_to_color': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('color_to_material', 'material_to_color'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
