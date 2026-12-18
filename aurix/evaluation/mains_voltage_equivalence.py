"""Pre-registered synthetic mains-voltage fixture.
Gate frozen BEFORE first execution
(docs/MAINS_VOLTAGE_EQUIVALENCE.md, sha256
81949e890aff5469d7e29a0d643ebc0708724f5ea8f883fefd7bfd2fccc28c86):
colloquial/nominal/bivolt Recall@10 delta >= +0.50,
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
from aurix.mains_voltage_equivalence import search_mains_voltage_equivalence
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
CONTEXTS = ('geladeira', 'freezer', 'microondas', 'chuveiro', 'ventilador', 'cafeteira')
_COLLOQUIAL = (('110v', '127v'), ('110 volts', '127v'), ('110v', '127 volts'))
_NOMINAL = (('127v', '110v'), ('127 volts', '110v'), ('127v', '110 volts'))
_BIVOLT = (('bivolt', '110/220v'), ('110/220v', 'bivolt'), ('bivolt', '127/220v'), ('127/220v', 'bivolt'))
_CORRECT = ('110v', '127v', 'bivolt')
GUARD_QUERIES = ('110v', '127v', 'bivolt', '110/220v', 'geladeira 220v', 'chuveiro 220v', 'geladeira 115v', 'geladeira 120v', 'geladeira 100v', 'geladeira 380v', 'geladeira 12v', 'geladeira 5v', 'geladeira 110', 'geladeira cento e dez volts', 'geladeira bivolt 110v', 'geladeira 110v 127v', 'geladeira bivolt 127/220v', 'transformador 110/220v geladeira', 'conversor bivolt geladeira', 'inversor 110v geladeira', 'estabilizador 110v geladeira', 'nobreak bivolt geladeira', 'gerador 127v geladeira', 'fiat 127v geladeira', 'carro 110v geladeira', 'moto 110v geladeira', 'motocicleta 127v geladeira', 'geladeira 110v cc', 'geladeira 127v cilindrada', 'bateria 110v geladeira', 'pilha 127v geladeira', 'carregador bivolt geladeira', 'usb 110v geladeira', 'fonte bivolt geladeira', 'geladeira 110v trifasico', 'geladeira 127v industrial', 'motor 110/220v geladeira', 'bomba bivolt geladeira', 'geladeira 110v 2 portas')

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

    def pairs(rows):
        return [(q, d, ctx) for q, d in rows for ctx in CONTEXTS]
    arms['colloquial_query'] = _arm(pairs(_COLLOQUIAL), 'colloquial')
    arms['nominal_query'] = _arm(pairs(_NOMINAL), 'nominal')
    arms['bivolt_word_query'] = _arm(pairs(_BIVOLT[0::2]), 'bivoltword')
    arms['bivolt_numeric_query'] = _arm(pairs(_BIVOLT[1::2]), 'bivoltnum')
    index = _base_index()
    cases = []
    for idx, (wf, ctx) in enumerate([(r, c) for r in _CORRECT for c in CONTEXTS]):
        doc_id = f'correct-doc-{idx}'
        index.register('syn', doc_id, title=ctx, body=f'{wf} {ctx} {ctx} {ctx} {ctx}')
        cases.append((f'{ctx} {wf}', doc_id))
    arms['correct'] = (index, cases)
    arms['nonsense'] = (_base_index(), [(f'{c} 110v', None) for c in CONTEXTS[:3]])
    arms['guard'] = (_base_index(), [(q, None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS = ('colloquial_query', 'nominal_query', 'bivolt_word_query', 'bivolt_numeric_query')

def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_mains_voltage_equivalence(index, query, limit=10)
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
