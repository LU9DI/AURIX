"""Synthetic gate for resistor color-code equivalence.
Pre-registered in docs/RESISTOR_COLOR_CODE_EQUIVALENCE.md
before first execution. Mechanism only; no holdout reuse."""
from __future__ import annotations
import math
import re
import time
import unicodedata
from aurix.resistor_color_code_equivalence import VALUE_TO_COLORS, search_with_resistor_color_code_rescue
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
    for i, (val, colors) in enumerate(VALUE_TO_COLORS.items()):
        span = '%s ohms' % val if form == 'value' else ' '.join(colors)
        docs['d%d' % i] = 'resistor componente %s' % span
    docs['distractor-1'] = 'resistor componente filme'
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
        r = _recall(search_with_resistor_color_code_rescue(index.search, q, 10), rel)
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
    val_idx = AndIndex(_corpus('value'))
    col_idx = AndIndex(_corpus('color'))
    val_q = []
    col_q = []
    for i, (val, colors) in enumerate(VALUE_TO_COLORS.items()):
        c = ' '.join(colors)
        val_q += [('resistor %s ohms' % val, 'd%d' % i), ('resistor componente %s ohms' % val, 'd%d' % i), ('%s ohms resistor' % val, 'd%d' % i)]
        col_q += [('resistor %s' % c, 'd%d' % i), ('resistor componente %s' % c, 'd%d' % i), ('%s resistor' % c, 'd%d' % i)]
    a = _direction(col_idx, val_q)
    b = _direction(val_idx, col_q)
    correct = [('resistor 220 ohms', val_idx), ('resistor vermelho vermelho marrom', col_idx), ('resistor 47 ohms', val_idx), ('resistor amarelo violeta preto', col_idx)]
    nonsense = [('resistor xyz', col_idx), ('xyz abc', val_idx), ('resistor componente', col_idx), ('', val_idx)]
    guard = [('220 ohms', col_idx), ('vermelho vermelho marrom', val_idx), ('resistor 11 ohms', col_idx), ('resistor 2200 ohms', col_idx), ('resistor 4,7 ohms', col_idx), ('resistor 1k ohms', col_idx), ('resistor vermelho vermelho vermelho', val_idx), ('resistor vermelho vermelho', val_idx), ('resistor vermelho vermelho marrom dourado', val_idx), ('resistor 220', col_idx), ('resistor ohms', col_idx), ('resistor 220 ohms vermelho vermelho marrom', col_idx), ('resistor 220 ohms preco', col_idx), ('tinta resistor vermelho vermelho marrom', val_idx), ('dois resistores 220 ohms', col_idx), ('2 resistores 220 ohms', col_idx), ('resistor vermelho', val_idx), ('led resistor 220 ohms', col_idx)]

    def identical(cases):
        return (sum((1 for q, idx in cases if idx.search(q, 10) == search_with_resistor_color_code_rescue(idx.search, q, 10))), len(cases))
    controls = {'correct': identical(correct), 'nonsense': identical(nonsense), 'guard': identical(guard)}
    passed = a['rescue_recall@10'] >= 0.95 and b['rescue_recall@10'] >= 0.95 and (a['rescue_recall@10'] > a['baseline_recall@10']) and (b['rescue_recall@10'] > b['baseline_recall@10']) and (a['only_baseline'] == 0) and (b['only_baseline'] == 0) and all((o == t for o, t in controls.values())) and (a['p95_ms'] < 5.0) and (b['p95_ms'] < 5.0)
    return {'value_to_color': a, 'color_to_value': b, 'controls': controls, 'passed': passed}
if __name__ == '__main__':
    r = run_gate()
    for n in ('value_to_color', 'color_to_value'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
