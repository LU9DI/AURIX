"""Synthetic gate for rebar gauge equivalence.
Pre-registered in docs/REBAR_GAUGE_EQUIVALENCE.md before
first execution. Mechanism only; no holdout reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.rebar_gauge_equivalence import MM_TO_FRACTION, search_with_rebar_gauge_rescue
_TOKEN = re.compile('\\d+/\\d+|\\d+(?:[.,]\\d+)?(?:mm)?|[a-z]+')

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
    for i, (mm, frac) in enumerate(MM_TO_FRACTION.items()):
        span = '%s mm' % mm if form == 'mm' else '%s polegada' % frac
        docs['d%d' % i] = 'vergalhao ferro barra %s' % span
    docs['distractor-1'] = 'vergalhao ferro barra liso'
    docs['distractor-2'] = 'camiseta roupa tamanho'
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
        r = _recall(search_with_rebar_gauge_rescue(index.search, q, 10), rel)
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
    mm_idx = AndIndex(_corpus('mm'))
    fr_idx = AndIndex(_corpus('frac'))
    mm_q = []
    fr_q = []
    for i, (mm, frac) in enumerate(MM_TO_FRACTION.items()):
        mm_q += [('vergalhao %s mm' % mm, 'd%d' % i), ('vergalhao ferro %s mm' % mm, 'd%d' % i), ('%s mm vergalhao barra' % mm, 'd%d' % i)]
        fr_q += [('vergalhao %s polegada' % frac, 'd%d' % i), ('vergalhao ferro %s polegada' % frac, 'd%d' % i), ('%s polegada vergalhao barra' % frac, 'd%d' % i)]
    a = _direction(fr_idx, mm_q)
    b = _direction(mm_idx, fr_q)
    correct = [('vergalhao 10 mm', mm_idx), ('vergalhao 3/8 polegada', fr_idx), ('barra 12,5 mm', mm_idx), ('barra 1/2 polegada', fr_idx)]
    nonsense = [('vergalhao xyz', fr_idx), ('xyz abc', mm_idx), ('vergalhao ferro', fr_idx), ('', mm_idx)]
    guard = [('10 mm', fr_idx), ('3/8 polegada', mm_idx), ('vergalhao 9 mm', fr_idx), ('vergalhao 14 mm', fr_idx), ('vergalhao 6,30 mm', fr_idx), ('vergalhao 1/3 polegada', mm_idx), ('vergalhao 7/8 polegada', mm_idx), ('vergalhao 2/4 polegada', mm_idx), ('vergalhao 3/8', mm_idx), ('vergalhao 10', fr_idx), ('vergalhao 10 mm 16 mm', fr_idx), ('vergalhao 10 mm 5/8 polegada', fr_idx), ('vergalhao 10 mm preco', fr_idx), ('cano vergalhao 3/8 polegada', mm_idx), ('duas barras 10 mm', fr_idx), ('camiseta vergalhao 10 mm', fr_idx), ('vergalhao polegada', mm_idx), ('vergalhao mm', fr_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_rebar_gauge_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'mm_to_fraction': a, 'fraction_to_mm': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('mm_to_fraction', 'fraction_to_mm'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
