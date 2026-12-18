"""Synthetic gate for CEFR level equivalence.
Pre-registered in docs/CEFR_LEVEL_EQUIVALENCE.md
before first execution. Mechanism only; no holdout
reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.cefr_level_equivalence import NAME_TO_CODE, search_with_cefr_level_rescue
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
    for i, (name, code) in enumerate(NAME_TO_CODE.items()):
        span = name if form == 'name' else code
        docs['d%d' % i] = 'cefr nivel idioma ingles %s referencia' % span
    docs['distractor-1'] = 'cefr nivel idioma ingles referencia'
    docs['distractor-2'] = 'curso ingles preco matricula'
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
        r = _recall(search_with_cefr_level_rescue(index.search, q, 10), rel)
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
    name_idx = AndIndex(_corpus('name'))
    code_idx = AndIndex(_corpus('code'))
    name_q = []
    code_q = []
    for i, (name, code) in enumerate(NAME_TO_CODE.items()):
        name_q += [('cefr %s' % name, 'd%d' % i), ('ingles cefr %s' % name, 'd%d' % i), ('nivel cefr %s' % name, 'd%d' % i)]
        code_q += [('cefr %s' % code, 'd%d' % i), ('ingles cefr %s' % code, 'd%d' % i), ('nivel cefr %s' % code, 'd%d' % i)]
    a = _direction(code_idx, name_q)
    b = _direction(name_idx, code_q)
    correct = [('ingles cefr intermediario', name_idx), ('ingles cefr b1', code_idx), ('cefr iniciante', name_idx), ('cefr c2', code_idx)]
    nonsense = [('cefr xyz', code_idx), ('xyz abc', name_idx), ('ingles cefr', code_idx), ('', name_idx)]
    guard = [('intermediario', code_idx), ('b1', name_idx), ('ingles intermediario', code_idx), ('ingles b1', name_idx), ('cefr basico', code_idx), ('cefr fluente', code_idx), ('cefr a3', name_idx), ('cefr d1', name_idx), ('cefr a', name_idx), ('cefr 1', name_idx), ('cefr a 1', name_idx), ('cefr um', name_idx), ('cefr intermediario b1', code_idx), ('cefr iniciante elementar', code_idx), ('cefr avancado preco', code_idx), ('matricula cefr b2', code_idx), ('cefr proficiencia desconto', code_idx), ('cefr intermediario mensalidade', code_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_cefr_level_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'name_to_code': a, 'code_to_name': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('name_to_code', 'code_to_name'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
