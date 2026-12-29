#!/usr/bin/env python3
"""Avaliacao final UNICA no lote selado 700 com variante congelada em
calibracao (frozen-model.json). Rodar uma vez; selecao nenhuma aqui."""
import hashlib, json, time
from pathlib import Path
import numpy as np
from features import TextStore, extract, metrics, rank_by_scores, rrf

HOME = Path.home()
OUT = HOME / "workspace/aurix-ataque-fracos"
PREV = HOME / "workspace/aurix-curtos-pipeline-9m"
MAIN = HOME / "workspace/aurix-corpus-maximo-ingestao"
SEAL = '11746db9d23b86672fbb3d12dae5675c3e716e28b8f9c19ef878a7104ef814eb'
BASE_RERANK = {'hotpotqa': 265, 'dbpedia-entity': 130, 'arguana': 77, 'pooled': 472}

def main():
    frozen = json.loads((OUT / 'frozen-model.json').read_text())
    seal = hashlib.sha256((MAIN / 'fresh-sealed.json').read_bytes()).hexdigest()
    assert seal == SEAL, seal
    rows = [json.loads(l) for l in open(PREV / 'per-query.jsonl')]
    assert len(rows) == 700, len(rows)
    w_by_bucket = frozen['w_by_bucket']
    variant = frozen['variant']
    store = TextStore()
    t0 = time.time()
    per_query = []
    agg = {}
    for r in rows:
        e = extract(r, store, w_by_bucket)
        cands = e['cands']
        rel = set(r['relevant_after'])
        # referencia A e fusao B (leitura pareada, sem selecao)
        a_top = sorted(e['a_score'], key=lambda d: (-e['a_score'][d], d))
        a_rest = [cands[i]['doc_id'] for i in e['order_equal'] if cands[i]['doc_id'] not in e['a_score']]
        ranked_a = a_top + a_rest
        w = w_by_bucket[e['bucket']]
        ranked_b = rank_by_scores(cands, [rrf(c, w) for c in cands])
        if variant == 'B':
            ranked = ranked_b
        else:
            model = frozen['model']
            X = np.array(e['X'], dtype=float)
            Z = (X - np.array(model['mu'])) / np.array(model['sd'])
            scores = Z @ np.array(model['coef']) + model['intercept']
            if variant == 'D':
                order_b = sorted(range(len(cands)),
                                 key=lambda i: (-rrf(cands[i], w), cands[i]['doc_id']))
                keep = set(order_b[:50])
                scores = np.array([s if i in keep else -1e18 for i, s in enumerate(scores)])
            ranked = rank_by_scores(cands, scores.tolist())
        a = agg.setdefault(r['source'], dict(n=0, r10=0, r30=0, mrr=0.0,
                                             a10=0, b10=0, gain_vs_a=0, loss_vs_a=0))
        r10, r30, mrr = metrics(ranked, rel)
        a10, _, _ = metrics(ranked_a, rel)
        b10, _, _ = metrics(ranked_b, rel)
        a['n'] += 1; a['r10'] += r10; a['r30'] += r30; a['mrr'] += mrr
        a['a10'] += a10; a['b10'] += b10
        a['gain_vs_a'] += 1 if r10 and not a10 else 0
        a['loss_vs_a'] += 1 if a10 and not r10 else 0
        per_query.append(dict(source=r['source'], query_id=r['query_id'], bucket=e['bucket'],
                              qlen=e['qlen'], ranked_top30=ranked[:30], r10=r10, r30=r30,
                              a10=a10, b10=b10))
    seconds = time.time() - t0
    out = {}
    for src, a in agg.items():
        out[src] = dict(n=a['n'], r10=a['r10'], r30=a['r30'],
                        r10_rate=round(a['r10'] / a['n'], 4),
                        r30_rate=round(a['r30'] / a['n'], 4),
                        mrr10=round(a['mrr'] / a['n'], 4),
                        referencia_A10=a['a10'], fusao_B10=a['b10'],
                        gain_vs_A=a['gain_vs_a'], loss_vs_A=a['loss_vs_a'],
                        base_rerank10=BASE_RERANK[src],
                        delta_vs_base=a['r10'] - BASE_RERANK[src])
    pooled = dict(n=sum(v['n'] for v in out.values()), r10=sum(v['r10'] for v in out.values()),
                  r30=sum(v['r30'] for v in out.values()),
                  referencia_A10=sum(v['referencia_A10'] for v in out.values()),
                  fusao_B10=sum(v['fusao_B10'] for v in out.values()),
                  base_rerank10=472)
    pooled['r10_rate'] = round(pooled['r10'] / pooled['n'], 4)
    pooled['delta_vs_base'] = pooled['r10'] - 472
    out['pooled'] = pooled
    crit = dict(
        pooled_maior_472=pooled['r10'] > 472,
        hotpotqa_sem_queda_2pp=out['hotpotqa']['r10'] >= 259,
        dbpedia_sem_queda_2pp=out['dbpedia-entity']['r10'] >= 126,
        arguana_sem_queda_2pp=out['arguana']['r10'] >= 73)
    crit['PASS'] = all(crit.values())
    alvos = dict(dbpedia_recuperar_134=out['dbpedia-entity']['r10'] >= 134,
                 arguana_82=out['arguana']['r10'] >= 82,
                 hotpotqa_manter_265=out['hotpotqa']['r10'] >= 265)
    result = dict(variant=variant, w_by_bucket=w_by_bucket, seal_sha256=seal,
                  seconds=round(seconds, 1), results=out, criterios=crit, alvos=alvos)
    (OUT / 'final-results.json').write_text(json.dumps(result, indent=1))
    with open(OUT / 'per-query-final.jsonl', 'w') as fh:
        for p in per_query:
            fh.write(json.dumps(p, ensure_ascii=False) + '\n')
    print('FINAL', json.dumps(result, indent=1), flush=True)

if __name__ == '__main__':
    main()
