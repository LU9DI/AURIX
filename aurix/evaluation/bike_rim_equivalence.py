"""Pre-registered synthetic bike-rim fixture.
Gate frozen BEFORE first execution
(docs/BIKE_RIM_EQUIVALENCE.md, sha256
c6487c1f7c34c659cbb372c7c54700a3d785a2781b29d13e8f581fad88a69120):
inch/letter Recall@10 delta >= +0.50, sign p < 0.01,
no baseline-only, correct/nonsense/guard identical,
rescue p95 < 80 ms. Synthetic only; spent holdouts
untouched; tiny standalone index stands in for
ContentIndex (no clone in staging; pytest absent).
Promotion = real corpus + Lucas.
"""
from __future__ import annotations
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any
from aurix.bike_rim_equivalence import search_bike_rim_equivalence
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
CONTEXTS = ('pneu', 'bicicleta', 'roda', 'mtb')
_INCH = (('aro 29', '700c'), ('29', '700c'), ('29 polegadas', '700c'), ('aro 27,5', '650b'), ('27,5', '650b'), ('27,5 polegadas', '650b'))
_LETTER = (('700c', 'aro 29'), ('700 c', '29'), ('650b', 'aro 27,5'), ('650 b', '27,5'))
_CORRECT = ('aro 29', '700c', 'aro 27,5', '650b')
GUARD_QUERIES = ('aro 29', '700c', '650b', 'aro 27,5', 'pneu aro 28', 'pneu aro 26', 'pneu aro 24', 'pneu aro 20', 'pneu 650c', 'pneu 700', 'pneu 622', 'pneu 584', 'pneu aro vinte e nove', 'pneu aro 29 700c', 'pneu aro 29 aro 27,5', 'pneu 700c 650b', 'pneu carro aro 29', 'pneu moto 700c', 'roda caminhao aro 29', 'pneu calibragem aro 29', 'pneu pressao 700c', 'parafuso bicicleta aro 29', 'capacete bicicleta 700c', 'camiseta bicicleta aro 29', 'pneu cano aro 29', 'pneu fio 700c', 'pneu madeira aro 29', 'pneu motor 650b', 'pneu 700x38', 'pneu aro 29 2.10', 'pneu 29x2', 'pneu 57-622')

def _tokens(text):
    folded = ''.join((c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))).lower()
    return _TOKEN_RE.findall(folded)

class TinyIndex:
    """Standalone AND/relaxed index for the staging gate."""

    def __init__(self) -> None:
        self._docs: list[dict[str, Any]] = []
        self._vocab: set[str] = set()

    def register(self, source: str, doc_id: str, *, title: str, body: str) -> None:
        counts = Counter(_tokens(title) + _tokens(body))
        self._vocab.update(counts)
        self._docs.append({'source': source, 'id': doc_id, 'counts': counts})

    def vocabulary_report(self, query: str) -> dict:
        return {'oov_terms': [t for t in _tokens(query) if t not in self._vocab]}

    def search(self, query: str, *, limit: int=10, ranking: str='current', candidates: str='relaxed') -> list[dict[str, Any]]:
        terms = list(dict.fromkeys(_tokens(query)))
        hits = []
        for doc in self._docs:
            present = [t for t in terms if doc['counts'].get(t)]
            if candidates == 'and' and len(present) < len(terms):
                continue
            if not present:
                continue
            score = sum((doc['counts'][t] for t in present))
            hits.append((-score, doc['id'], {'source': doc['source'], 'id': doc['id'], 'score': score}))
        hits.sort(key=lambda h: (h[0], h[1]))
        return [h[2] for h in hits[:limit]]

def _base_index():
    index = TinyIndex()
    for i in range(300):
        index.register('syn', f'filler-{i}', title=f'geral{i}', body=f'contexto geral item{i}')
    for ctx in CONTEXTS:
        for i in range(30):
            index.register('syn', f'repeater-{ctx}-{i}', title=f'{ctx} {ctx} {ctx} {ctx}', body=f'{ctx} registro geral')
    return index

def _arm(pairs, prefix):
    index = _base_index()
    out = []
    for idx, (qf, df, ctx) in enumerate(pairs):
        doc_id = f'{prefix}-doc-{idx}'
        index.register('syn', doc_id, title='registro', body=f'{df} {ctx} lote')
        out.append((f'{ctx} {qf}', doc_id))
    return (index, out)

def build_arms():
    arms = {}
    arms['inch_query'] = _arm([(q, d, ctx) for q, d in _INCH for ctx in CONTEXTS], 'inch')
    arms['letter_query'] = _arm([(q, d, ctx) for q, d in _LETTER for ctx in CONTEXTS], 'letter')
    index = _base_index()
    cases = []
    for idx, (wf, ctx) in enumerate([(r, c) for r in _CORRECT for c in CONTEXTS]):
        doc_id = f'correct-doc-{idx}'
        index.register('syn', doc_id, title=ctx, body=f'{wf} {ctx} {ctx} {ctx} {ctx}')
        cases.append((f'{ctx} {wf}', doc_id))
    arms['correct'] = (index, cases)
    arms['nonsense'] = (_base_index(), [(f'{c} aro 29', None) for c in CONTEXTS[:3]])
    arms['guard'] = (_base_index(), [(q, None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS = ('inch_query', 'letter_query')

def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_bike_rim_equivalence(index, query, limit=10)
            if arm in _RESCUE_ARMS:
                latencies.append((time.perf_counter() - start) * 1000)
            base_ids = [h['id'] for h in baseline]
            rescue_ids = [h['id'] for h in rescued]
            if target is not None:
                base_hits += target in base_ids
                rescue_hits += target in rescue_ids
                only_base += target in base_ids and target not in rescue_ids
            identical += base_ids == rescue_ids
        n = len(cases)
        entry: dict[str, Any] = {'n': n, 'identical': identical}
        if arm in _RESCUE_ARMS or arm == 'correct':
            entry['baseline_recall@10'] = base_hits / n
            entry['rescue_recall@10'] = rescue_hits / n
            entry['delta'] = (rescue_hits - base_hits) / n
            entry['only_baseline'] = only_base
            wins = rescue_hits - base_hits + only_base
            discordant = wins + only_base
            entry['sign_p'] = sum((math.comb(discordant, k) for k in range(wins, discordant + 1))) / 2 ** discordant if discordant else 1.0
        report[arm] = entry
    latencies.sort()
    report['rescue_p95_ms'] = latencies[min(len(latencies) - 1, math.ceil(0.95 * len(latencies)) - 1)]
    report['pass'] = all((report[a]['delta'] >= 0.5 and report[a]['sign_p'] < 0.01 and (report[a]['only_baseline'] == 0) for a in _RESCUE_ARMS)) and all((report[a]['identical'] == report[a]['n'] for a in ('correct', 'nonsense', 'guard'))) and (report['rescue_p95_ms'] < 80)
    return report
if __name__ == '__main__':
    import json
    print(json.dumps(run_gate(), indent=2))
