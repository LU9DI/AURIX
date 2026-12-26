#!/usr/bin/env python3
"""Medicao pareada no lote fresco selado 700: BM25 9M, BM25 curtos, fundido RRF k=60.
Formula e criterios no PREREG.md. Nao reseleciona queries, nao treina no test."""
import hashlib, json, re, sqlite3, statistics, time
from multiprocessing import Pool
from pathlib import Path

MAIN = Path.home() / "workspace/aurix-corpus-maximo-ingestao"
OUT = Path.home() / "workspace/aurix-curtos-pipeline-9m"
TOKEN = re.compile(r'[a-z0-9]+')
STOP = set('the of and a an in to is was for on with as by at from or be are were it its this that these those which who whom what when where why how do does did can could should would may might not no yes if then than so such into about between through after before during each other some any all'.split())

_alias_main = _alias_shorts = _db_main = _db_shorts = None

def init(alias_main, alias_shorts):
    global _alias_main, _alias_shorts, _db_main, _db_shorts
    _alias_main, _alias_shorts = alias_main, alias_shorts
    _db_main = sqlite3.connect(f"file:{MAIN}/corpus.sqlite?mode=ro", uri=True)
    _db_main.execute('PRAGMA cache_size=-250000'); _db_main.execute('PRAGMA mmap_size=8589934592')
    _db_shorts = sqlite3.connect(f"file:{OUT}/shorts.sqlite?mode=ro", uri=True)
    _db_shorts.execute('PRAGMA cache_size=-100000'); _db_shorts.execute('PRAGMA mmap_size=4294967296')

def covered_main(doc_id):
    kept = _alias_main.get(doc_id, doc_id)
    return kept, bool(_db_main.execute('SELECT 1 FROM dedup WHERE kept_id=? LIMIT 1', (kept,)).fetchone())

def covered_after(doc_id):
    kept, cov = covered_main(doc_id)
    if cov:
        return kept, True, True
    if doc_id in _alias_shorts:
        return _alias_shorts[doc_id], False, True
    row = _db_shorts.execute(
        'SELECT 1 FROM cand WHERE doc_id=? AND dup9m=0 AND dup_short=0 LIMIT 1', (doc_id,)).fetchone()
    return doc_id, False, bool(row)

def retrieve(db, match, source, qid):
    t0 = time.perf_counter()
    rows = db.execute('SELECT rowid, doc_id FROM fts WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT 101',
                      (match,)).fetchall()
    dt = time.perf_counter() - t0
    ranked = [(r[1], r[0]) for r in rows]
    if source == 'arguana':
        ranked = [(d, rid) for d, rid in ranked if d != f"beir-arguana:{qid}"]
    return ranked[:100], dt

def work(c):
    map_b, map_a = {}, {}
    for d in c['relevant']:
        kept_b, cb = covered_main(d)
        kept_a, _, ca = covered_after(d)
        map_b[kept_b] = map_b.get(kept_b, False) or cb
        map_a[kept_a] = map_a.get(kept_a, False) or ca
    rel_before, rel_after = set(map_b), set(map_a)
    cov_b = sum(map_b.values()); cov_a = sum(map_a.values())
    terms = [t for t in dict.fromkeys(TOKEN.findall(c['query'].lower())) if t not in STOP][:16]
    if not terms:
        return dict(source=c['source'], query_id=c['query_id'], query=c['query'],
                    relevant_before=sorted(rel_before), relevant_after=sorted(rel_after),
                    rel_total=len(c['relevant']), covered_before=cov_b, covered_after=cov_a,
                    main=[], shorts=[], lat_main=0.0, lat_shorts=0.0)
    match = ' OR '.join(f'"{t}"' for t in terms)
    main_ranked, lat_m = retrieve(_db_main, match, c['source'], c['query_id'])
    shorts_ranked, lat_s = retrieve(_db_shorts, match, c['source'], c['query_id'])
    return dict(source=c['source'], query_id=c['query_id'], query=c['query'],
                relevant_before=sorted(rel_before), relevant_after=sorted(rel_after),
                rel_total=len(c['relevant']), covered_before=cov_b, covered_after=cov_a,
                main=[list(x) for x in main_ranked], shorts=[list(x) for x in shorts_ranked],
                lat_main=round(lat_m, 4), lat_shorts=round(lat_s, 4))

def fuse(main_ranked, shorts_ranked):
    score, origin = {}, {}
    for layer, ranked in (('main', main_ranked), ('shorts', shorts_ranked)):
        for i, (doc_id, rid) in enumerate(ranked):
            score[doc_id] = score.get(doc_id, 0.0) + 1.0 / (60 + i + 1)
            origin.setdefault(doc_id, (layer, rid))
    ordered = sorted(score, key=lambda d: (-score[d], d))
    return [(d, origin[d][0], origin[d][1]) for d in ordered[:100]]

def metrics(ranked_ids, rel):
    hits = [i for i, d in enumerate(ranked_ids) if d in rel]
    return (1 if hits and hits[0] < 10 else 0,
            1 if hits and hits[0] < 30 else 0,
            1.0 / (hits[0] + 1) if hits and hits[0] < 10 else 0.0)

def main():
    sealed_bytes = (MAIN / 'fresh-sealed.json').read_bytes()
    seal = hashlib.sha256(sealed_bytes).hexdigest()
    assert seal == '11746db9d23b86672fbb3d12dae5675c3e716e28b8f9c19ef878a7104ef814eb', seal
    sealed = json.loads(sealed_bytes)
    print('sealed', len(sealed), seal, flush=True)
    db = sqlite3.connect(f"file:{MAIN}/corpus.sqlite?mode=ro", uri=True)
    alias_main = dict(db.execute('SELECT doc_id, kept_id FROM alias')); db.close()
    db = sqlite3.connect(OUT / 'shorts.sqlite')
    db.execute('CREATE INDEX IF NOT EXISTS cand_docid ON cand(doc_id)'); db.commit()
    alias_shorts = dict(db.execute('SELECT doc_id, kept_id FROM alias')); db.close()
    print('alias main', len(alias_main), 'shorts', len(alias_shorts), flush=True)
    t0 = time.time(); results = []
    with Pool(4, initializer=init, initargs=(alias_main, alias_shorts)) as pool:
        for i, r in enumerate(pool.imap(work, sealed, chunksize=2)):
            results.append(r)
            if (i + 1) % 50 == 0:
                print(i + 1, round(time.time() - t0, 1), flush=True)
    with open(OUT / 'per-query.jsonl', 'w') as fh:
        for r in results:
            fused = fuse(r['main'], r['shorts'])
            r['fused'] = [list(x) for x in fused]
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    # agregacao pareada
    agg = {}
    for r in results:
        a = agg.setdefault(r['source'], dict(n=0, rel_total=0, covered_before=0, covered_after=0,
            main10=0, main30=0, main_mrr=0.0, shorts10=0, shorts30=0, shorts_mrr=0.0,
            fused10=0, fused30=0, fused_mrr=0.0, lat_main=[], lat_shorts=[]))
        a['n'] += 1; a['rel_total'] += r['rel_total']
        a['covered_before'] += r['covered_before']; a['covered_after'] += r['covered_after']
        for name, ranked, rel in (('main', [d for d, _ in r['main']], set(r['relevant_before'])),
                                  ('shorts', [d for d, _ in r['shorts']], set(r['relevant_after'])),
                                  ('fused', [d for d, _, _ in r['fused']], set(r['relevant_after']))):
            r10, r30, mrr = metrics(ranked, rel)
            a[f'{name}10'] += r10; a[f'{name}30'] += r30; a[f'{name}_mrr'] += mrr
        a['lat_main'].append(r['lat_main']); a['lat_shorts'].append(r['lat_shorts'])
    def finish(a):
        out = {k: v for k, v in a.items() if not k.startswith('lat_')}
        for name in ('main', 'shorts', 'fused'):
            out[f'{name}_mrr10'] = round(a[f'{name}_mrr'] / a['n'], 4); del out[f'{name}_mrr']
            out[f'{name}10_rate'] = round(a[f'{name}10'] / a['n'], 4)
            out[f'{name}30_rate'] = round(a[f'{name}30'] / a['n'], 4)
        for layer in ('main', 'shorts'):
            lat = sorted(a[f'lat_{layer}'])
            out[f'lat_{layer}_median_s'] = round(statistics.median(lat), 4)
            out[f'lat_{layer}_p95_s'] = round(lat[int(0.95 * len(lat)) - 1], 4)
            out[f'lat_{layer}_mean_s'] = round(statistics.mean(lat), 4)
        out['coverage_before_rate'] = round(a['covered_before'] / a['rel_total'], 4)
        out['coverage_after_rate'] = round(a['covered_after'] / a['rel_total'], 4)
        return out
    out = {name: finish(a) for name, a in agg.items()}
    pooled = dict(n=0, rel_total=0, covered_before=0, covered_after=0)
    for name in ('main', 'shorts', 'fused'):
        for k in (f'{name}10', f'{name}30'):
            pooled[k] = sum(v[k] for v in out.values())
    for k in ('n', 'rel_total', 'covered_before', 'covered_after'):
        pooled[k] = sum(v[k] for v in out.values())
    pooled['coverage_before_rate'] = round(pooled['covered_before'] / pooled['rel_total'], 4)
    pooled['coverage_after_rate'] = round(pooled['covered_after'] / pooled['rel_total'], 4)
    out['pooled'] = pooled
    out['seal_sha256'] = seal
    out['seconds'] = round(time.time() - t0, 1)
    out['baseline_frozen'] = dict(recall10=451, recall30=513, hotpotqa10=241, dbpedia10=134, arguana10=76,
                                  covered_before=6400, rel_total=8566)
    crit = dict(
        cobertura_mais_5pp=pooled['covered_after'] >= 6829,
        recall10_fundido_min_465=pooled['fused10'] >= 465,
        recall30_fundido_min_520=pooled['fused30'] >= 520,
        nenhum_conjunto_cai_mais_2pp=(out['hotpotqa']['fused10'] >= 235 and
                                      out['dbpedia-entity']['fused10'] >= 130 and
                                      out['arguana']['fused10'] >= 72),
        main_reproduz_baseline=(pooled['main10'] == 451 and pooled['main30'] == 513))
    crit['PASS_curtos'] = all(v for k, v in crit.items() if k != 'main_reproduz_baseline')
    out['criterios_prereg'] = crit
    (OUT / 'results.json').write_text(json.dumps(out, indent=1))
    print('RESULTS', json.dumps(out, indent=1), flush=True)

if __name__ == '__main__':
    main()
