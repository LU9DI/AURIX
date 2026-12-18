"""Synthetic gate for network cable category equivalence.
Pre-registered in
docs/NETWORK_CABLE_CATEGORY_EQUIVALENCE.md before first
execution. Mechanism only; no holdout reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.network_cable_category_equivalence import CATEGORY_TO_MHZ, search_with_network_cable_category_rescue
_TOKEN = re.compile('[a-z0-9]+(?:[.,][0-9]+)?')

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
    for i, (cat, mhz) in enumerate(CATEGORY_TO_MHZ.items()):
        span = cat if form == 'category' else '%s mhz' % mhz
        docs['d%d' % i] = 'cabo de rede %s' % span
    docs['distractor-1'] = 'cabo de rede par trancado'
    docs['distractor-2'] = 'roteador wifi dual band'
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
        r = _recall(search_with_network_cable_category_rescue(index.search, q, 10), rel)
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
    cat_idx = AndIndex(_corpus('category'))
    mhz_idx = AndIndex(_corpus('frequency'))
    cat_q = []
    mhz_q = []
    for i, (cat, mhz) in enumerate(CATEGORY_TO_MHZ.items()):
        cat_q += [('cabo de rede %s' % cat, 'd%d' % i), ('cabo rede %s' % cat, 'd%d' % i), ('%s cabo' % cat, 'd%d' % i)]
        mhz_q += [('cabo de rede %s mhz' % mhz, 'd%d' % i), ('cabo rede %s mhz' % mhz, 'd%d' % i), ('%s mhz cabo' % mhz, 'd%d' % i)]
    a = _direction(mhz_idx, cat_q)
    b = _direction(cat_idx, mhz_q)
    correct = [('cabo de rede cat6', cat_idx), ('cabo de rede 250 mhz', mhz_idx), ('cabo rede cat5e', cat_idx), ('cabo rede 2000 mhz', mhz_idx)]
    nonsense = [('cabo xyz', mhz_idx), ('xyz abc', cat_idx), ('cabo rede', mhz_idx), ('', cat_idx)]
    guard = [('cat6', mhz_idx), ('250 mhz', cat_idx), ('cabo de rede cat5', mhz_idx), ('cabo de rede cat6b', mhz_idx), ('cabo de rede cat7a', mhz_idx), ('cabo de rede cat8.1', mhz_idx), ('cabo de rede cat9', mhz_idx), ('cabo de rede 125 mhz', cat_idx), ('cabo de rede 300 mhz', cat_idx), ('cabo de rede 2 ghz', cat_idx), ('cabo de rede cat6 250 mhz', mhz_idx), ('cabo de rede cat6 cat7', mhz_idx), ('cabo de rede cat6 preco', mhz_idx), ('wifi cabo de rede cat6', mhz_idx), ('dois cabos cat6', mhz_idx), ('2 cabos cat6', mhz_idx), ('cabo de rede 250', cat_idx), ('fibra cabo cat6', mhz_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_network_cable_category_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'category_to_frequency': a, 'frequency_to_category': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('category_to_frequency', 'frequency_to_category'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
