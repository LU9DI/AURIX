"""Synthetic gate for blood type equivalence.

Pre-registered in docs/BLOOD_TYPE_EQUIVALENCE.md before
first execution. Mechanism only: two synthetic corpora
(extenso-form only / symbol-form only), a tiny standalone
AND index standing in for the real index, no holdout
reuse, no real corpus.
"""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.blood_type_equivalence import WORD_TO_SYMBOL, search_with_blood_type_rescue
_TOKEN = re.compile('(?<![a-z])(?:ab|a|b|o)[+-](?![a-z0-9])|[a-z]+|[0-9]+')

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
    for i, (word, symbol) in enumerate(WORD_TO_SYMBOL.items()):
        span = ' '.join(word) if form == 'word' else symbol
        docs['d%d' % i] = 'sangue tipo %s doacao' % span
    docs['distractor-1'] = 'sangue tipo regras doacao'
    docs['distractor-2'] = 'nota a+ escola boletim'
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
        r = _recall(search_with_blood_type_rescue(index.search, query, 10), relevant)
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
    word_index = AndIndex(_corpus('word'))
    symbol_index = AndIndex(_corpus('symbol'))
    word_q = []
    symbol_q = []
    for i, (word, symbol) in enumerate(WORD_TO_SYMBOL.items()):
        w = ' '.join(word)
        word_q += [('sangue %s' % w, 'd%d' % i), ('tipo %s sangue' % w, 'd%d' % i), ('doacao sangue %s' % w, 'd%d' % i)]
        symbol_q += [('sangue %s' % symbol, 'd%d' % i), ('tipo %s sangue' % symbol, 'd%d' % i), ('doacao sangue %s' % symbol, 'd%d' % i)]
    word_dir = _direction(symbol_index, word_q)
    symbol_dir = _direction(word_index, symbol_q)
    correct = [('sangue o positivo', word_index), ('sangue o+', symbol_index), ('tipo ab negativo sangue', word_index), ('tipo ab- sangue', symbol_index)]
    nonsense = [('sangue xyz', symbol_index), ('xyz abc', word_index), ('sangue', symbol_index), ('', word_index)]
    guard = [('o positivo', symbol_index), ('sangue c positivo', symbol_index), ('sangue a pos', symbol_index), ('sangue a neutro', symbol_index), ('sangue rh positivo', symbol_index), ('sangue o positivo negativo', symbol_index), ('sangue o+ positivo', word_index), ('sangue o+ a+', word_index), ('sangue o positivo a negativo', symbol_index), ('sangue o positivo 2026', symbol_index), ('nota a+ escola', word_index), ('sangue a+ nota', word_index), ('sangue o positivo gravidez', symbol_index), ('sangue o+ bateria', word_index), ('sangue ab positivo saldo', symbol_index), ('sangue o- prova', word_index), ('sangue tipo o++', word_index)]

    def identical(cases):
        ok = sum((1 for q, idx in cases if idx.search(q, 10) == search_with_blood_type_rescue(idx.search, q, 10)))
        return (ok, len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = word_dir['rescue_recall@10'] >= 0.95 and symbol_dir['rescue_recall@10'] >= 0.95 and (word_dir['rescue_recall@10'] > word_dir['baseline_recall@10']) and (symbol_dir['rescue_recall@10'] > symbol_dir['baseline_recall@10']) and (word_dir['only_baseline'] == 0) and (symbol_dir['only_baseline'] == 0) and all((ok == t for ok, t in controls.values())) and (word_dir['p95_ms'] < 5.0) and (symbol_dir['p95_ms'] < 5.0)
    return {'word_to_symbol': word_dir, 'symbol_to_word': symbol_dir, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    result = run_gate()
    for name in ('word_to_symbol', 'symbol_to_word'):
        d = result[name]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (name, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for name, (ok, total) in result['controls'].items():
        print('control %s %d/%d identical' % (name, ok, total))
    print('GATE', 'PASS' if result['passed'] else 'FAIL')
