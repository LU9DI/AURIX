#!/usr/bin/env python3
"""Calibracao BEIR dev (hotpotqa+dbpedia): recuperacao BM25 top-100/camada.
Regras no PREREG.md. Test selado: IDs lidos SO para exclusao. Corpus ro."""
import hashlib, json, re, sqlite3, sys, time, zipfile
from multiprocessing import Pool
from pathlib import Path

HOME = Path.home()
MAIN = HOME / "workspace/aurix-corpus-maximo-ingestao"
SHORTS = HOME / "workspace/aurix-curtos-pipeline-9m"
RAW = HOME / "workspace/aurix-corpus-maximo/raw/beir"
OUT = HOME / "workspace/aurix-ataque-fracos"
TOKEN = re.compile(r"[a-z0-9]+")
STOP = set('the of and a an in to is was for on with as by at from or be are were it its this that these those which who whom what when where why how do does did can could should would may might not no yes if then than so such into about between through after before during each other some any all'.split())

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

def load_dev(name):
    zpath = RAW / f"{name}.zip"
    qrels = {}
    with zipfile.ZipFile(zpath) as z:
        with z.open(f"{name}/qrels/dev.tsv") as f:
            header = f.readline()
            for line in f:
                parts = line.decode('utf-8').rstrip('\n').split('\t')
                if len(parts) < 3:
                    continue
                qid, doc, score = parts[0], parts[1], float(parts[2])
                if score > 0:
                    qrels.setdefault(qid, {})[doc] = max(score, qrels.get(qid, {}).get(doc, 0))
        queries = {}
        with z.open(f"{name}/queries.jsonl") as f:
            for line in f:
                r = json.loads(line)
                if r['_id'] in qrels:
                    queries[r['_id']] = r['text']
    return qrels, queries

def sample_ids(qids, cap):
    ordered = sorted(qids, key=lambda q: hashlib.sha256(q.encode()).hexdigest())
    return ordered[:cap] if cap else ordered

_alias_main = _alias_shorts = _db_main = _db_shorts = None
def init(alias_main, alias_shorts):
    global _alias_main, _alias_shorts, _db_main, _db_shorts
    _alias_main, _alias_shorts = alias_main, alias_shorts
    _db_main = sqlite3.connect(f"file:{MAIN}/corpus.sqlite?mode=ro", uri=True)
    _db_main.execute('PRAGMA cache_size=-100000'); _db_main.execute('PRAGMA mmap_size=4294967296')
    _db_shorts = sqlite3.connect(f"file:{SHORTS}/shorts.sqlite?mode=ro", uri=True)
    _db_shorts.execute('PRAGMA cache_size=-50000'); _db_shorts.execute('PRAGMA mmap_size=2147483648')

def retrieve(db, match):
    t0 = time.perf_counter()
    rows = db.execute('SELECT rowid, doc_id FROM fts WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT 100',
                      (match,)).fetchall()
    return [[r[1], r[0]] for r in rows], time.perf_counter() - t0

def work(c):
    rel = {}
    for doc, grade in c['relevant_raw'].items():
        kept = _alias_main.get(doc) or _alias_shorts.get(doc) or doc
        rel[kept] = max(grade, rel.get(kept, 0))
    terms = [t for t in dict.fromkeys(TOKEN.findall(c['query'].lower())) if t not in STOP][:16]
    if not terms:
        return dict(source=c['source'], query_id=c['query_id'], query=c['query'],
                    relevant=rel, main=[], shorts=[], lat_main=0.0, lat_shorts=0.0)
    match = ' OR '.join(f'"{t}"' for t in terms)
    main, lat_m = retrieve(_db_main, match)
    shorts, lat_s = retrieve(_db_shorts, match)
    return dict(source=c['source'], query_id=c['query_id'], query=c['query'],
                relevant=rel, main=main, shorts=shorts,
                lat_main=round(lat_m, 4), lat_shorts=round(lat_s, 4))

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else '--triage'
    hotpot_cap = 200 if '--hotpot200' in sys.argv else 300
    meta = {}
    for name in ('hotpotqa', 'dbpedia-entity', 'arguana'):
        meta[name] = sha256_file(RAW / f"{name}.zip")
        print('zip sha256', name, meta[name], flush=True)
    sealed_ids = set()
    for r in json.loads((MAIN / 'fresh-sealed.json').read_bytes()):
        sealed_ids.add(r['query_id'])  # so o ID, para exclusao
    print('sealed ids (exclusao)', len(sealed_ids), flush=True)
    cases = []
    for name, cap in (('hotpotqa', hotpot_cap), ('dbpedia-entity', 150)):
        qrels, queries = load_dev(name)
        qids = [q for q in qrels if q in queries and q not in sealed_ids]
        chosen = sample_ids(qids, cap if name == 'hotpotqa' else (150 if len(qids) > 150 else None))
        print(name, 'dev qrels queries', len(qrels), 'com texto', len(queries),
              'elegiveis', len(qids), 'escolhidas', len(chosen), flush=True)
        meta[name + '_dev_queries'] = len(qrels)
        meta[name + '_chosen'] = len(chosen)
        for qid in chosen:
            cases.append(dict(source=name, query_id=qid, query=queries[qid],
                              relevant_raw={f"beir-{name}:{d}": g for d, g in qrels[qid].items()}))
    (OUT / 'calib-meta.json').write_text(json.dumps(meta, indent=1))
    if mode == '--triage':
        triage = [c for c in cases if c['source'] == 'hotpotqa'][:30] + \
                 [c for c in cases if c['source'] == 'dbpedia-entity'][:30]
        todo = triage
    else:
        todo = cases
    cache_path = OUT / 'calib-cache.jsonl'
    cached = {}
    if cache_path.exists():
        for line in open(cache_path):
            r = json.loads(line)
            cached[(r['source'], r['query_id'])] = r
    pending = [c for c in todo if (c['source'], c['query_id']) not in cached]
    print(mode, 'todo', len(todo), 'cached', len(todo) - len(pending), 'pending', len(pending), flush=True)
    if pending:
        db = sqlite3.connect(f"file:{MAIN}/corpus.sqlite?mode=ro", uri=True)
        alias_main = dict(db.execute('SELECT doc_id, kept_id FROM alias')); db.close()
        db = sqlite3.connect(f"file:{SHORTS}/shorts.sqlite?mode=ro", uri=True)
        alias_shorts = dict(db.execute('SELECT doc_id, kept_id FROM alias')); db.close()
        print('alias', len(alias_main), len(alias_shorts), flush=True)
        t0 = time.time()
        with Pool(3, initializer=init, initargs=(alias_main, alias_shorts)) as pool, \
             open(cache_path, 'a') as fh:
            for i, r in enumerate(pool.imap(work, pending, chunksize=2)):
                fh.write(json.dumps(r, ensure_ascii=False) + '\n'); fh.flush()
                cached[(r['source'], r['query_id'])] = r
                if (i + 1) % 25 == 0:
                    print(i + 1, '/', len(pending), round(time.time() - t0, 1), 's', flush=True)
        print('retrieval seconds', round(time.time() - t0, 1), flush=True)
    if mode == '--full':
        with open(OUT / 'calib-candidates.jsonl', 'w') as fh:
            for c in cases:
                fh.write(json.dumps(cached[(c['source'], c['query_id'])], ensure_ascii=False) + '\n')
        print('wrote calib-candidates.jsonl', len(cases), flush=True)

if __name__ == '__main__':
    main()
