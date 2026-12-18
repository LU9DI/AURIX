"""Synthetic gate for fire-extinguisher class
equivalence. Pre-registered in
docs/FIRE_EXTINGUISHER_CLASS_EQUIVALENCE.md
before first execution. Mechanism only; no holdout
reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.fire_extinguisher_class_equivalence import LETTER_TO_MATERIAL, search_with_fire_extinguisher_class_rescue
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
    for i, (letter, material) in enumerate(LETTER_TO_MATERIAL.items()):
        span = 'classe %s' % letter if form == 'letter' else material
        docs['d%d' % i] = 'extintor incendio fogo combate %s referencia' % span
    docs['distractor-1'] = 'extintor incendio referencia'
    docs['distractor-2'] = 'preco loja extintor promocao'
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
        r = _recall(search_with_fire_extinguisher_class_rescue(index.search, q, 10), rel)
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
    letter_idx = AndIndex(_corpus('letter'))
    material_idx = AndIndex(_corpus('material'))
    letter_q = []
    material_q = []
    for i, (letter, material) in enumerate(LETTER_TO_MATERIAL.items()):
        letter_q += [('extintor classe %s' % letter, 'd%d' % i), ('incendio classe %s' % letter, 'd%d' % i), ('fogo classe %s' % letter, 'd%d' % i)]
        material_q += [('extintor %s' % material, 'd%d' % i), ('incendio %s' % material, 'd%d' % i), ('fogo %s' % material, 'd%d' % i)]
    a = _direction(material_idx, letter_q)
    b = _direction(letter_idx, material_q)
    correct = [('extintor classe a', letter_idx), ('extintor solidos', material_idx), ('fogo classe k', letter_idx), ('combate gorduras', material_idx)]
    nonsense = [('extintor xyz', material_idx), ('xyz abc', letter_idx), ('extintor', material_idx), ('', letter_idx)]
    guard = [('classe b', material_idx), ('inflamaveis', letter_idx), ('recarga classe b', material_idx), ('recarga inflamaveis', letter_idx), ('extintor classe e', material_idx), ('extintor classe f', material_idx), ('extintor classe', material_idx), ('extintor inflamavel', letter_idx), ('extintor liquidos', letter_idx), ('extintor oleo', letter_idx), ('extintor classe 1', letter_idx), ('extintor classe um', letter_idx), ('extintor classe a classe b', material_idx), ('extintor classe a solidos', material_idx), ('preco extintor classe b', material_idx), ('extintor inflamaveis loja', letter_idx), ('comprar extintor eletricos', letter_idx), ('extintor classe c carro', material_idx), ('casa fogo classe a', material_idx), ('promocao extintor gorduras', letter_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_fire_extinguisher_class_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'letter_to_material': a, 'material_to_letter': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('letter_to_material', 'material_to_letter'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
