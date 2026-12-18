"""Synthetic gate for CNH category equivalence.

Pre-registered in docs/CNH_CATEGORY_EQUIVALENCE.md before
first execution. Mechanism only: two synthetic corpora
(vehicle-form only / category-form only), a tiny
standalone AND index standing in for the real index, no
holdout reuse, no real corpus.
"""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.cnh_category_equivalence import CATEGORY_TO_VEHICLE, search_with_cnh_category_rescue
_TOKEN = re.compile('[a-z0-9]+')

def _tokens(text):
    folded = unicodedata.normalize('NFKD', text.lower())
    folded = ''.join((c for c in folded if not unicodedata.combining(c)))
    return set(_TOKEN.findall(folded))

class AndIndex:
    """Minimal AND index: doc matches iff it contains every
    query token. Deterministic order by doc id."""

    def __init__(self, docs):
        self.docs = {d: _tokens(t) for d, t in docs.items()}

    def search(self, query, limit=10):
        wanted = _tokens(query)
        if not wanted:
            return []
        hits = [d for d in sorted(self.docs) if wanted <= self.docs[d]]
        return [{'id': d} for d in hits[:limit]]

def _corpus(form):
    docs = {}
    for i, (cat, vehicle) in enumerate(CATEGORY_TO_VEHICLE.items()):
        span = vehicle if form == 'vehicle' else 'categoria ' + cat
        docs['d%d' % i] = 'cnh habilitacao carteira motorista %s' % span
    docs['distractor-1'] = 'cnh habilitacao carteira motorista regras'
    docs['distractor-2'] = 'comprar motocicleta loja preco'
    docs['distractor-3'] = 'salada tomate cebola'
    return docs

def _recall(results, relevant):
    return 1.0 if relevant in [r['id'] for r in results[:10]] else 0.0

def _sign_p(wins, losses):
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum((math.comb(n, k) for k in range(max(wins, losses), n + 1)))
    return min(1.0, 2.0 * tail / 2 ** n)

def _direction(index, queries):
    base = rescue = only_base = wins = losses = 0
    lat = []
    for query, relevant in queries:
        b = _recall(index.search(query, 10), relevant)
        t0 = time.perf_counter()
        r = _recall(search_with_cnh_category_rescue(index.search, query, 10), relevant)
        lat.append((time.perf_counter() - t0) * 1000.0)
        base += b
        rescue += r
        if b and (not r):
            only_base += 1
            losses += 1
        if r and (not b):
            wins += 1
    lat.sort()
    p95 = lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)]
    return {'n': len(queries), 'baseline_recall@10': base / len(queries), 'rescue_recall@10': rescue / len(queries), 'only_baseline': only_base, 'sign_p': _sign_p(wins, losses), 'p95_ms': p95}

def run_gate():
    vehicle_index = AndIndex(_corpus('vehicle'))
    category_index = AndIndex(_corpus('category'))
    vehicle_q = []
    category_q = []
    for i, (cat, vehicle) in enumerate(CATEGORY_TO_VEHICLE.items()):
        vehicle_q += [('cnh %s' % vehicle, 'd%d' % i), ('carteira motorista %s' % vehicle, 'd%d' % i), ('habilitacao %s cnh' % vehicle, 'd%d' % i)]
        category_q += [('cnh categoria %s' % cat, 'd%d' % i), ('carteira motorista categoria %s' % cat, 'd%d' % i), ('habilitacao categoria %s cnh' % cat, 'd%d' % i)]
    v_dir = _direction(category_index, vehicle_q)
    c_dir = _direction(vehicle_index, category_q)
    correct = [('cnh automovel', vehicle_index), ('cnh categoria b', category_index), ('carteira motorista onibus', vehicle_index), ('carteira motorista categoria d', category_index)]
    nonsense = [('cnh xyz', category_index), ('xyz abc', vehicle_index), ('cnh', category_index), ('', vehicle_index)]
    guard = [('automovel', category_index), ('categoria b', vehicle_index), ('cnh categoria f', vehicle_index), ('cnh categoria ab', vehicle_index), ('cnh categoria g', vehicle_index), ('cnh motocicletas', category_index), ('cnh automoveis', category_index), ('cnh categoria b automovel', vehicle_index), ('cnh categoria b categoria a', vehicle_index), ('cnh automovel motocicleta', category_index), ('cnh categoria b 2026', vehicle_index), ('comprar motocicleta cnh', category_index), ('cnh automovel aluguel', category_index), ('cnh categoria b preco', vehicle_index), ('futebol categoria b cnh', vehicle_index), ('cnh carreta oficina', category_index), ('categoria cnh automovel', category_index)]

    def identical(cases):
        ok = sum((1 for q, idx in cases if idx.search(q, 10) == search_with_cnh_category_rescue(idx.search, q, 10)))
        return (ok, len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = v_dir['rescue_recall@10'] >= 0.95 and c_dir['rescue_recall@10'] >= 0.95 and (v_dir['rescue_recall@10'] > v_dir['baseline_recall@10']) and (c_dir['rescue_recall@10'] > c_dir['baseline_recall@10']) and (v_dir['only_baseline'] == 0) and (c_dir['only_baseline'] == 0) and all((ok == t for ok, t in controls.values())) and (v_dir['p95_ms'] < 5.0) and (c_dir['p95_ms'] < 5.0)
    return {'vehicle_to_category': v_dir, 'category_to_vehicle': c_dir, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    result = run_gate()
    for name in ('vehicle_to_category', 'category_to_vehicle'):
        d = result[name]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (name, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for name, (ok, total) in result['controls'].items():
        print('control %s %d/%d identical' % (name, ok, total))
    print('GATE', 'PASS' if result['passed'] else 'FAIL')
