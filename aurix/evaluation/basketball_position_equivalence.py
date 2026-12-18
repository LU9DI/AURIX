"""Synthetic gate for basketball position equivalence.
Pre-registered in docs/BASKETBALL_POSITION_EQUIVALENCE.md
before first execution. Mechanism only; no holdout
reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.basketball_position_equivalence import NUMBER_TO_NAME, search_with_basketball_position_rescue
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
    for i, (n, name) in enumerate(NUMBER_TO_NAME.items()):
        span = n if form == 'number' else name
        docs['d%d' % i] = 'basquete posicao quadra %s referencia' % span
    docs['distractor-1'] = 'basquete posicao referencia'
    docs['distractor-2'] = 'preco loja camisa promocao'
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
        r = _recall(search_with_basketball_position_rescue(index.search, q, 10), rel)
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
    number_idx = AndIndex(_corpus('number'))
    name_idx = AndIndex(_corpus('name'))
    number_q = []
    name_q = []
    for i, (n, name) in enumerate(NUMBER_TO_NAME.items()):
        number_q += [('basquete posicao %s' % n, 'd%d' % i), ('posicao %s' % n, 'd%d' % i), ('quadra %s' % n, 'd%d' % i)]
        name_q += [('basquete posicao %s' % name, 'd%d' % i), ('posicao %s' % name, 'd%d' % i), ('quadra %s' % name, 'd%d' % i)]
    a = _direction(name_idx, number_q)
    b = _direction(number_idx, name_q)
    correct = [('basquete posicao 1', number_idx), ('basquete posicao armador', name_idx), ('posicao 5', number_idx), ('quadra ala', name_idx)]
    nonsense = [('basquete xyz', name_idx), ('xyz abc', number_idx), ('basquete', name_idx), ('', number_idx)]
    guard = [('1', name_idx), ('armador', number_idx), ('jogo 1', name_idx), ('jogo armador', number_idx), ('basquete posicao 6', name_idx), ('basquete posicao 0', name_idx), ('basquete posicao 23', name_idx), ('basquete posicao cinco', name_idx), ('basquete posicao centro', number_idx), ('basquete point guard', number_idx), ('posicao armadores', number_idx), ('basquete posicao 1 armador', name_idx), ('basquete posicao 1 2', name_idx), ('basquete armador pivo', number_idx), ('camisa basquete posicao 1', name_idx), ('futebol posicao 1', name_idx), ('comprar basquete ala', number_idx), ('loja basquete posicao 5', name_idx), ('promocao quadra pivo', number_idx), ('tenis basquete armador', number_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_basketball_position_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'number_to_name': a, 'name_to_number': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('number_to_name', 'name_to_number'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
