"""Pre-registered synthetic TV diagonal fixture.
Gate frozen BEFORE first execution
(docs/TV_DIAGONAL_EQUIVALENCE.md, sha256
4de261f35584c4b6f0d7667d7929e319bea7aeeeafd15d377a0fd74d56e07caf):
inch/compact/cm Recall@10 delta >= +0.50,
sign p < 0.01, no baseline-only, correct/nonsense/
guard identical, rescue p95 < 80 ms. Synthetic only;
spent holdouts untouched; tiny standalone index stands
in for ContentIndex (no clone in staging; pytest
absent). Promotion = real corpus + Lucas.
"""
from __future__ import annotations
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any
from aurix.tv_diagonal_equivalence import search_tv_diagonal_equivalence
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
CONTEXTS = ('tv', 'televisor', 'televisao')
_SIZES = (('32', '81'), ('43', '109'), ('50', '127'), ('55', '140'), ('65', '165'), ('75', '191'))
_INCH = tuple(((f'{i} polegadas', f'{c} cm') for i, c in _SIZES))
_COMPACT = tuple(((f'{i}pol', f'{c}cm') for i, c in _SIZES))
_CM = tuple(((f'{c} centimetros', f'{i} pol') for i, c in _SIZES))
_CORRECT = tuple((f'{i} polegadas' for i, c in _SIZES))
GUARD_QUERIES = ('55 polegadas', '140 cm', 'tv 40 polegadas', 'tv 102 cm', 'tv 49 polegadas', 'tv 100 cm', 'tv 55', 'tv polegadas', 'tv cinquenta polegadas', 'tv 55 polegadas 140 cm', 'tv 55 polegadas 65 polegadas', 'tv 32 a 55 polegadas', 'tv 55 polegadas suporte', 'tv 55 polegadas parede', 'tv 55 polegadas articulado', 'tv 55 polegadas monitor', 'tv 55 polegadas notebook', 'tv 55 polegadas celular', 'tv 55 polegadas tablet', 'tv 55 polegadas projetor', 'tv 140 cm largura', 'tv 140 cm altura', 'tv 140 cm profundidade', 'tv 140 cm caixa', 'tv 140 cm embalagem', 'tv 55 polegadas resolucao', 'tv 55 polegadas 4k')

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
        out.append((f'{qf} {ctx}', doc_id))
    return (index, out)

def build_arms():
    arms = {}

    def pairs(rows):
        return [(q, d, ctx) for q, d in rows for ctx in CONTEXTS]
    arms['inch_query'] = _arm(pairs(_INCH), 'inch')
    arms['compact_query'] = _arm(pairs(_COMPACT), 'compact')
    arms['cm_query'] = _arm(pairs(_CM), 'cm')
    index = _base_index()
    cases = []
    for idx, (wf, ctx) in enumerate([(r, c) for r in _CORRECT for c in CONTEXTS]):
        doc_id = f'correct-doc-{idx}'
        index.register('syn', doc_id, title=ctx, body=f'{wf} {ctx} {ctx}')
        cases.append((f'{wf} {ctx}', doc_id))
    arms['correct'] = (index, cases)
    arms['nonsense'] = (_base_index(), [(f'55 polegadas {c}', None) for c in CONTEXTS])
    arms['guard'] = (_base_index(), [(q, None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS = ('inch_query', 'compact_query', 'cm_query')

def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_tv_diagonal_equivalence(index, query, limit=10)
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
