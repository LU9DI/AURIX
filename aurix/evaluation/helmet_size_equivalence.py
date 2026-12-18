"""Pre-registered synthetic helmet-size fixture.
Gate frozen BEFORE first execution
(docs/HELMET_SIZE_EQUIVALENCE.md, sha256
717965c3bf21c5cfe0d241601ca801f8d87c05ce5af1cbd947f232f9add92ceb):
numeric/letter Recall@10 delta >= +0.50, sign p < 0.01,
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
from aurix.helmet_size_equivalence import search_helmet_size_equivalence
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
CONTEXTS = ('capacete', 'moto', 'viseira', 'motociclista')
_ROWS = (('56', 'p'), ('58', 'm'), ('60', 'g'), ('62', 'gg'))
_CORRECT = ('58', 'm', 'tamanho g', '56')
GUARD_QUERIES = ('58', 'm', 'tamanho m', 'capacete 54', 'capacete 64', 'capacete 57', 'capacete 59', 'capacete pp', 'capacete xg', 'capacete s', 'capacete l', 'capacete xl', 'capacete cinquenta e oito', 'capacete 58 m', 'capacete 58 60', 'capacete p m', 'capacete bicicleta m', 'capacete bike 58', 'capacete construcao g', 'capacete seguranca 60', 'capacete skate p', 'capacete infantil 56', 'capacete crianca m', 'camiseta capacete m', 'luva capacete g', 'capacete equitacao 58', 'capacete soldagem 60', 'capacete esqui m', 'capacete 58 2024', 'capacete 58 viseira 2')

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
    arms['numeric_query'] = _arm([(c, n, ctx) for c, n in _ROWS for ctx in CONTEXTS], 'numeric')
    arms['letter_query'] = _arm([(n, c, ctx) for c, n in _ROWS for ctx in CONTEXTS], 'letter')
    index = _base_index()
    cases = []
    for idx, (wf, ctx) in enumerate([(r, c) for r in _CORRECT for c in CONTEXTS]):
        doc_id = f'correct-doc-{idx}'
        index.register('syn', doc_id, title=ctx, body=f'{wf} {ctx} {ctx} {ctx} {ctx}')
        cases.append((f'{ctx} {wf}', doc_id))
    arms['correct'] = (index, cases)
    arms['nonsense'] = (_base_index(), [(f'{c} 58', None) for c in CONTEXTS[:3]])
    arms['guard'] = (_base_index(), [(q, None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS = ('numeric_query', 'letter_query')

def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_helmet_size_equivalence(index, query, limit=10)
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
