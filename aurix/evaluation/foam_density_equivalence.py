"""Synthetic gate for foam density equivalence.

Pre-registered in docs/FOAM_DENSITY_EQUIVALENCE.md
before first execution. Mechanism only: two synthetic
corpora (code-form only / spelled-form only), a tiny
standalone AND index standing in for the real index,
no holdout reuse, no real corpus.
"""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.foam_density_equivalence import CODE_TO_SPELLED, search_with_foam_density_rescue
_TOKEN = re.compile('[a-z0-9]+')

def _tokens(text):
    folded = unicodedata.normalize('NFKD', text.lower())
    folded = ''.join((c for c in folded if not unicodedata.combining(c)))
    return set(_TOKEN.findall(folded))

class AndIndex:
    """Minimal AND index: doc matches iff it contains
    every query token. Deterministic order by doc id."""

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
    for i, (code, spelled) in enumerate(CODE_TO_SPELLED.items()):
        span = 'd' + code if form == 'code' else 'densidade ' + spelled
        docs['d%d' % i] = 'espuma colchao travesseiro %s' % span
    docs['distractor-1'] = 'espuma colchao travesseiro capa'
    docs['distractor-2'] = 'vitamina suplemento exame'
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
        r = _recall(search_with_foam_density_rescue(index.search, query, 10), relevant)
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
    code_index = AndIndex(_corpus('code'))
    spelled_index = AndIndex(_corpus('spelled'))
    code_q = []
    spelled_q = []
    for i, (code, spelled) in enumerate(CODE_TO_SPELLED.items()):
        code_q += [('espuma d%s' % code, 'd%d' % i), ('colchao espuma d%s' % code, 'd%d' % i), ('d%s espuma' % code, 'd%d' % i)]
        spelled_q += [('espuma densidade %s' % spelled, 'd%d' % i), ('colchao espuma densidade %s' % spelled, 'd%d' % i), ('densidade %s espuma' % spelled, 'd%d' % i)]
    c_dir = _direction(spelled_index, code_q)
    s_dir = _direction(code_index, spelled_q)
    correct = [('espuma d33', code_index), ('espuma densidade trinta e tres', spelled_index), ('colchao espuma d40', code_index), ('colchao espuma densidade quarenta', spelled_index)]
    nonsense = [('espuma xyz', spelled_index), ('xyz abc', code_index), ('espuma', spelled_index), ('', code_index)]
    guard = [('d33', spelled_index), ('densidade trinta e tres', code_index), ('espuma d30', spelled_index), ('espuma d50', spelled_index), ('espuma densidade trinta', code_index), ('espuma densidade 33', spelled_index), ('espuma 33', spelled_index), ('espuma d 33', spelled_index), ('espuma trinta e tres', code_index), ('espuma d33 d40', spelled_index), ('espuma d33 densidade quarenta', spelled_index), ('vitamina espuma d33', spelled_index), ('espuma d33 preco', spelled_index), ('exame espuma densidade quarenta', code_index), ('espuma densidade', spelled_index), ('sofa d35', spelled_index), ('espuma densidade cinco', code_index)]

    def identical(cases):
        ok = sum((1 for q, idx in cases if idx.search(q, 10) == search_with_foam_density_rescue(idx.search, q, 10)))
        return (ok, len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = c_dir['rescue_recall@10'] >= 0.95 and s_dir['rescue_recall@10'] >= 0.95 and (c_dir['rescue_recall@10'] > c_dir['baseline_recall@10']) and (s_dir['rescue_recall@10'] > s_dir['baseline_recall@10']) and (c_dir['only_baseline'] == 0) and (s_dir['only_baseline'] == 0) and all((ok == t for ok, t in controls.values())) and (c_dir['p95_ms'] < 5.0) and (s_dir['p95_ms'] < 5.0)
    return {'code_to_spelled': c_dir, 'spelled_to_code': s_dir, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    result = run_gate()
    for name in ('code_to_spelled', 'spelled_to_code'):
        d = result[name]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (name, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for name, (ok, total) in result['controls'].items():
        print('control %s %d/%d identical' % (name, ok, total))
    print('GATE', 'PASS' if result['passed'] else 'FAIL')
