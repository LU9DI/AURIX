"""Pre-registered synthetic hair-color fixture.
Gate frozen BEFORE first execution
(docs/HAIR_COLOR_EQUIVALENCE.md, sha256
06d86aa5547a4d2c08fe6b44480a9d29484132ef3435461a76692009f2769c03):
code/name Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms. Synthetic only; spent holdouts untouched;
tiny standalone index stands in for ContentIndex (no
clone in staging; pytest absent). Promotion = real
corpus + Lucas.
"""
from __future__ import annotations
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any
from aurix.hair_color_equivalence import search_hair_color_equivalence
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
CONTEXTS = ('tintura', 'coloracao', 'tonalizante', 'cabelo')
_ROWS = (('1.0', 'preto'), ('3.0', 'castanho escuro'), ('4.0', 'castanho medio'), ('5.0', 'castanho claro'), ('6.0', 'loiro escuro'), ('7.0', 'loiro medio'), ('8.0', 'loiro claro'), ('9.0', 'loiro muito claro'), ('10.0', 'loiro clarissimo'))
_CORRECT = ('7.0', 'loiro medio', 'preto', 'castanho claro')
GUARD_QUERIES = ('7.0', 'loiro medio', 'preto', 'tintura 2.0', 'tintura 11.0', 'tintura 12.0', 'tintura 7.1', 'tintura 7.3', 'tintura 6.66', 'tintura loiro', 'tintura castanho', 'tintura 70', 'tintura sete ponto zero', 'tintura 7.0 loiro medio', 'tintura 7.0 8.0', 'tintura barba preto', 'tintura sobrancelha castanho medio', 'henna cabelo castanho escuro', 'descolorante cabelo loiro claro', 'peruca loiro medio cabelo', 'aplique cabelo castanho claro', 'batom tintura castanho claro', 'esmalte tintura preto', 'coloracao parede preto', 'tintura couro castanho medio', 'tintura acinzentado 7.0', 'tintura loiro mel cabelo', 'tintura castanho chocolate cabelo', 'tintura 7.0 dourado', 'tintura preto azulado cabelo', 'tintura cobre 7.0 cabelo', 'tintura 7.0 60ml', 'tintura 7.0 volume 20')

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
    arms['code_query'] = _arm([(c, n, ctx) for c, n in _ROWS for ctx in CONTEXTS], 'code')
    arms['name_query'] = _arm([(n, c, ctx) for c, n in _ROWS for ctx in CONTEXTS], 'name')
    index = _base_index()
    cases = []
    for idx, (wf, ctx) in enumerate([(r, c) for r in _CORRECT for c in CONTEXTS]):
        doc_id = f'correct-doc-{idx}'
        index.register('syn', doc_id, title=ctx, body=f'{wf} {ctx} {ctx} {ctx} {ctx}')
        cases.append((f'{ctx} {wf}', doc_id))
    arms['correct'] = (index, cases)
    arms['nonsense'] = (_base_index(), [(f'{c} 7.0', None) for c in CONTEXTS[:3]])
    arms['guard'] = (_base_index(), [(q, None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS = ('code_query', 'name_query')

def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_hair_color_equivalence(index, query, limit=10)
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
