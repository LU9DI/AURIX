"""Synthetic gate for age-rating equivalence.

Pre-registered in docs/AGE_RATING_EQUIVALENCE.md before
first execution. Mechanism only: two synthetic corpora
(code-form only / spelled-form only), a tiny standalone
AND index standing in for the real index, no holdout
reuse, no real corpus.
"""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.age_rating_equivalence import CODE_TO_SPELLED, search_with_age_rating_rescue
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
        span = code if form == 'code' else spelled
        docs['d%d' % i] = 'classificacao indicativa filme cinema %s' % span
    docs['distractor-1'] = 'classificacao indicativa filme cinema regras'
    docs['distractor-2'] = 'concurso classificacao tabela nota'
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
        r = _recall(search_with_age_rating_rescue(index.search, query, 10), relevant)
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
        code_q += [('filme classificacao %s' % code, 'd%d' % i), ('classificacao indicativa %s' % code, 'd%d' % i), ('cinema %s classificacao' % code, 'd%d' % i)]
        spelled_q += [('filme classificacao %s' % spelled, 'd%d' % i), ('classificacao indicativa %s' % spelled, 'd%d' % i), ('cinema %s classificacao' % spelled, 'd%d' % i)]
    c_dir = _direction(spelled_index, code_q)
    s_dir = _direction(code_index, spelled_q)
    correct = [('filme classificacao 12', code_index), ('filme classificacao doze anos', spelled_index), ('classificacao indicativa l', code_index), ('classificacao indicativa livre', spelled_index)]
    nonsense = [('filme xyz', spelled_index), ('xyz abc', code_index), ('classificacao', spelled_index), ('', code_index)]
    guard = [('12', spelled_index), ('doze anos', code_index), ('filme classificacao 8', spelled_index), ('filme classificacao 11', spelled_index), ('filme classificacao 13', spelled_index), ('filme classificacao 20', spelled_index), ('filme classificacao doze', code_index), ('filme classificacao 12 anos', spelled_index), ('filme classificacao livres', code_index), ('filme classificacao 12 doze anos', spelled_index), ('filme classificacao 12 16', spelled_index), ('filme classificacao livre doze anos', code_index), ('concurso classificacao 12', spelled_index), ('filme classificacao 12 ingresso', spelled_index), ('aniversario doze anos filme', code_index), ('idade doze anos classificacao', code_index), ('futebol classificacao livre', code_index)]

    def identical(cases):
        ok = sum((1 for q, idx in cases if idx.search(q, 10) == search_with_age_rating_rescue(idx.search, q, 10)))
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
