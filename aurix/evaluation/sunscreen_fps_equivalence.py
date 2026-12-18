"""Synthetic gate for sunscreen FPS equivalence.

Pre-registered in docs/SUNSCREEN_FPS_EQUIVALENCE.md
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
from aurix.sunscreen_fps_equivalence import CODE_TO_SPELLED, search_with_sunscreen_fps_rescue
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
    for i, (code, spelled) in enumerate(CODE_TO_SPELLED.items()):
        span = 'fps ' + code if form == 'code' else 'fator ' + spelled
        docs['d%d' % i] = 'protetor solar filtro pele %s' % span
    docs['distractor-1'] = 'protetor solar filtro pele regras'
    docs['distractor-2'] = 'jogo video monitor quadros'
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
        r = _recall(search_with_sunscreen_fps_rescue(index.search, query, 10), relevant)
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
        code_q += [('protetor solar fps %s' % code, 'd%d' % i), ('filtro pele fps %s' % code, 'd%d' % i), ('solar fps %s protetor' % code, 'd%d' % i)]
        spelled_q += [('protetor solar fator %s' % spelled, 'd%d' % i), ('filtro pele fator %s' % spelled, 'd%d' % i), ('solar fator %s protetor' % spelled, 'd%d' % i)]
    c_dir = _direction(spelled_index, code_q)
    s_dir = _direction(code_index, spelled_q)
    correct = [('protetor solar fps 30', code_index), ('protetor solar fator trinta', spelled_index), ('filtro pele fps 50', code_index), ('filtro pele fator cinquenta', spelled_index)]
    nonsense = [('protetor xyz', spelled_index), ('xyz abc', code_index), ('protetor', spelled_index), ('', code_index)]
    guard = [('fps 30', spelled_index), ('fator trinta', code_index), ('protetor solar fps 8', spelled_index), ('protetor solar fps 20', spelled_index), ('protetor solar fps 40', spelled_index), ('protetor solar fps 90', spelled_index), ('protetor solar fator vinte', code_index), ('protetor solar fps trinta', code_index), ('protetor solar fator 30', spelled_index), ('protetor solar 30', spelled_index), ('protetor solar trinta', code_index), ('protetor solar fps 30 fator cinquenta', spelled_index), ('protetor solar fps 30 fps 50', spelled_index), ('jogo video fps 30 protetor', spelled_index), ('protetor solar fps 30 preco', spelled_index), ('aniversario fator trinta protetor', code_index), ('temperatura graus protetor fps 30', spelled_index)]

    def identical(cases):
        ok = sum((1 for q, idx in cases if idx.search(q, 10) == search_with_sunscreen_fps_rescue(idx.search, q, 10)))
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
