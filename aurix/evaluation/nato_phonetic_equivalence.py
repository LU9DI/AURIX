"""Synthetic gate for NATO phonetic equivalence.
Pre-registered in docs/NATO_PHONETIC_EQUIVALENCE.md
before first execution. Mechanism only; no holdout
reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.nato_phonetic_equivalence import NAME_TO_LETTER, search_with_nato_phonetic_rescue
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
    for i, (name, letter) in enumerate(NAME_TO_LETTER.items()):
        span = name if form == 'name' else letter
        docs['d%d' % i] = 'alfabeto fonetico nato %s referencia soletrar' % span
    docs['distractor-1'] = 'alfabeto fonetico nato referencia'
    docs['distractor-2'] = 'hotel reserva preco viagem'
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
        r = _recall(search_with_nato_phonetic_rescue(index.search, q, 10), rel)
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
    letter_idx = AndIndex(_corpus('letter'))
    name_q = []
    letter_q = []
    for i, (name, letter) in enumerate(NAME_TO_LETTER.items()):
        name_q += [('fonetico %s' % name, 'd%d' % i), ('alfabeto fonetico %s' % name, 'd%d' % i), ('nato %s' % name, 'd%d' % i)]
        letter_q += [('fonetico %s' % letter, 'd%d' % i), ('alfabeto fonetico %s' % letter, 'd%d' % i), ('nato %s' % letter, 'd%d' % i)]
    a = _direction(letter_idx, name_q)
    b = _direction(name_idx, letter_q)
    correct = [('alfabeto fonetico alfa', name_idx), ('alfabeto fonetico a', letter_idx), ('fonetico zulu', name_idx), ('nato z', letter_idx)]
    nonsense = [('fonetico xyz', letter_idx), ('xyz abc', name_idx), ('alfabeto fonetico', letter_idx), ('', name_idx)]
    guard = [('alfa', letter_idx), ('a', name_idx), ('alfabeto alfa', letter_idx), ('alfabeto a', name_idx), ('fonetico alpha', letter_idx), ('fonetico juliet', letter_idx), ('fonetico whisky', letter_idx), ('fonetico eco', letter_idx), ('fonetico x ray', letter_idx), ('fonetico xis', letter_idx), ('fonetico uniforme', letter_idx), ('fonetico 1', name_idx), ('fonetico um', name_idx), ('fonetico alfa bravo', letter_idx), ('fonetico alfa a', letter_idx), ('fonetico hotel reserva', letter_idx), ('preco fonetico b', letter_idx), ('fonetico tango desconto', letter_idx), ('viagem fonetico india', letter_idx), ('fonetico oscar premio', letter_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_nato_phonetic_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'name_to_letter': a, 'letter_to_name': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('name_to_letter', 'letter_to_name'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
