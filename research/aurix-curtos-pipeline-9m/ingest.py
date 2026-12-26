#!/usr/bin/env python3
"""Camada de curtos 50-199: extracao paralela por fonte + dedup global via
sort/join SQL + indice FTS5 separado. Corpus principal somente leitura.
Sem download, sem executar codigo baixado. Ver PREREG.md."""
import bz2, gzip, hashlib, importlib.util, json, os, re, sqlite3, sys, time, zipfile
import xml.etree.ElementTree as ET
from multiprocessing import Pool
from pathlib import Path

ROOT = Path.home() / "workspace/aurix-corpus-maximo"
MAIN = Path.home() / "workspace/aurix-corpus-maximo-ingestao"
OUT = Path.home() / "workspace/aurix-curtos-pipeline-9m"
CAND = OUT / "candidates"

# Padrao de segredo e normalizacao importados do script original (sem reinterpretar)
_spec = importlib.util.spec_from_file_location("orig_run", MAIN / "run.py")
_orig = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_orig)
SECRET, EMAIL, norm, split_of = _orig.SECRET, _orig.EMAIL, _orig.norm, _orig.split_of

WS = re.compile(r'\s+')
TPL = re.compile(r'\{\{[^{}]*\}\}')
LINK = re.compile(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]')
MISC = re.compile(r"'''?|\[https?://\S+ ([^\]]*)\]|<[^>]+>|==+|__\w+__")

def clean(t):
    t = t or ''
    if '@' in t:
        t = EMAIL.sub('[email]', t)
    return WS.sub(' ', t).strip()

def wikitext_clean(t):
    # Equivalente ao original; fast-path so pula regex cujo gatilho nao existe.
    t = t or ''
    if '{{' in t:
        t = TPL.sub(' ', t)
    if '[[' in t:
        t = LINK.sub(r'\1', t)
    if ("'" in t) or ('[http' in t) or ('<' in t) or ('==' in t) or ('__' in t):
        t = MISC.sub(r'\1', t)
    return clean(t)

def beir(name):
    with zipfile.ZipFile(ROOT / f'raw/beir/{name}.zip') as z:
        fn = [n for n in z.namelist() if n.endswith('corpus.jsonl')][0]
        with z.open(fn) as f:
            for line in f:
                d = json.loads(line)
                yield f"beir-{name}:{d['_id']}", d.get('title', ''), d.get('text', ''), (d.get('title') or str(d['_id']))[:80]

def openalex():
    with gzip.open(ROOT / 'processed/openalex-en-abstracts.jsonl.gz', 'rt') as f:
        for line in f:
            d = json.loads(line)
            yield f"openalex:{d.get('id','')}", d.get('title', ''), d.get('abstract', ''), (d.get('title') or '')[:80]

def squad():
    for part in ['train-v2.0.json', 'dev-v2.0.json']:
        data = json.loads((ROOT / f'raw/squad/{part}').read_text())
        for art in data['data']:
            for i, p in enumerate(art['paragraphs']):
                yield f"squad:{art['title']}#p{i}", art['title'], p['context'], art['title']

def wikimedia(proj):
    path = ROOT / f'raw/wikimedia/{proj}-latest-pages-articles.xml.bz2'
    with bz2.open(path, 'rb') as f:
        for _, el in ET.iterparse(f, events=('end',)):
            if el.tag.endswith('}page'):
                ns = title = txt = None
                for ch in el:
                    tag = ch.tag.rsplit('}', 1)[-1]
                    if tag == 'ns': ns = ch.text
                    elif tag == 'title': title = ch.text or ''
                    elif tag == 'revision':
                        for g in ch:
                            if g.tag.rsplit('}', 1)[-1] == 'text':
                                txt = g.text or ''
                if ns == '0' and txt is not None and not txt.upper().startswith('#REDIRECT'):
                    yield f"{proj}:{title}", title, wikitext_clean(txt[:60000]), title
                el.clear()

def markdown(repo, sub=''):
    base = ROOT / 'raw/docs' / repo / sub
    for p in sorted(base.rglob('*.md')):
        try: txt = p.read_text(errors='ignore')
        except Exception: continue
        yield f"docs-{repo}:{p.relative_to(base)}", p.stem, clean(txt), str(p.parent)

# (source, license, share_alike, factory-name, arg) — ordem de prioridade do PREREG
SOURCES = [
    ('wikimedia-simplewiki', 'CC BY-SA 4.0', True, 'wikimedia', 'simplewiki'),
    ('wikimedia-enwikibooks', 'CC BY-SA 4.0', True, 'wikimedia', 'enwikibooks'),
    ('wikimedia-enwikiquote', 'CC BY-SA 4.0', True, 'wikimedia', 'enwikiquote'),
    ('wikimedia-enwikiversity', 'CC BY-SA 4.0', True, 'wikimedia', 'enwikiversity'),
    ('wikimedia-enwikivoyage', 'CC BY-SA 4.0', True, 'wikimedia', 'enwikivoyage'),
    ('wikimedia-enwikinews', 'CC BY 2.5', False, 'wikimedia', 'enwikinews'),
    ('beir-hotpotqa', 'CC BY-SA 4.0', True, 'beir', 'hotpotqa'),
    ('beir-dbpedia-entity', 'CC BY-SA 3.0', True, 'beir', 'dbpedia-entity'),
    ('beir-arguana', 'CC BY-SA 4.0', True, 'beir', 'arguana'),
    ('openalex', 'CC0 1.0', False, 'openalex', None),
    ('squad', 'CC BY-SA 4.0', True, 'squad', None),
    ('docs-mdn', 'CC BY-SA 2.5', True, 'markdown', ('mdn-content', '')),
    ('docs-kubernetes', 'CC BY 4.0', False, 'markdown', ('kubernetes-website', '')),
    ('docs-rust-book', 'MIT/Apache-2.0', False, 'markdown', ('rust-book', '')),
    ('docs-github', 'CC BY 4.0', False, 'markdown', ('github-docs', 'content')),
]
FACTORIES = {'beir': beir, 'openalex': lambda a: openalex(), 'squad': lambda a: squad(),
             'wikimedia': wikimedia, 'markdown': lambda a: markdown(*a)}

def extract_one(src):
    source, lic, sa, fac, arg = src
    cand_path = CAND / f"{source}.jsonl.gz"
    stats_path = CAND / f"{source}.stats.json"
    if cand_path.exists() and stats_path.exists():
        return source, json.loads(stats_path.read_text()), 'cached'
    t0 = time.time()
    st = dict(seen=0, longo=0, curto_demais=0, secret=0, candidates=0)
    tmp = CAND / f"{source}.jsonl.gz.tmp"
    with gzip.open(tmp, 'wt', compresslevel=1) as fh:
        for doc_id, title, text, topic in FACTORIES[fac](arg):
            st['seen'] += 1
            text = clean(text)
            n = len(text)
            if n >= 200: st['longo'] += 1; continue
            if n < 50: st['curto_demais'] += 1; continue
            if SECRET.search(text): st['secret'] += 1; continue
            h = hashlib.sha256(norm(title + ' ' + text).encode()).digest()
            rec = dict(doc_id=doc_id, source=source, license=lic, share_alike=sa,
                       title=title, text=text, topic=topic,
                       split=split_of(topic or doc_id), sha256=h.hex())
            fh.write(json.dumps(rec, ensure_ascii=False, separators=(',',':')) + '\n')
            st['candidates'] += 1
    os.replace(tmp, cand_path)
    st['seconds'] = round(time.time() - t0, 1)
    stats_path.write_text(json.dumps(st, indent=1))
    return source, st, 'done'

def phase_extract():
    CAND.mkdir(parents=True, exist_ok=True)
    # ordem de execucao por tamanho esperado (prioridade de dedup e outra, fixa)
    order = ['beir-dbpedia-entity', 'beir-hotpotqa', 'openalex', 'wikimedia-simplewiki',
             'wikimedia-enwikiquote', 'wikimedia-enwikibooks', 'wikimedia-enwikiversity',
             'wikimedia-enwikivoyage', 'wikimedia-enwikinews', 'beir-arguana', 'squad',
             'docs-mdn', 'docs-github', 'docs-kubernetes', 'docs-rust-book']
    by_name = {s[0]: s for s in SOURCES}
    with Pool(4) as pool:
        for source, st, how in pool.imap_unordered(extract_one, [by_name[n] for n in order]):
            print('EXTRACT', source, how, st, flush=True)

def phase_dedup_index():
    db = sqlite3.connect(OUT / 'shorts.sqlite')
    db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-250000;')
    db.execute('CREATE TABLE IF NOT EXISTS cand(seq INTEGER PRIMARY KEY, h BLOB, source TEXT, doc_id TEXT, dup9m INTEGER DEFAULT 0, dup_short INTEGER DEFAULT 0)')
    db.execute('CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)')
    done = dict(db.execute('SELECT k,v FROM meta'))
    if 'cand_loaded' not in done:
        seq = 0; batch = []
        for source, *_ in SOURCES:
            with gzip.open(CAND / f"{source}.jsonl.gz", 'rt') as f:
                for line in f:
                    d = json.loads(line)
                    batch.append((seq, bytes.fromhex(d['sha256']), source, d['doc_id']))
                    seq += 1
                    if len(batch) >= 20000:
                        db.executemany('INSERT INTO cand(seq,h,source,doc_id) VALUES(?,?,?,?)', batch); batch = []
            print('CAND loaded', source, 'seq', seq, flush=True)
        if batch: db.executemany('INSERT INTO cand(seq,h,source,doc_id) VALUES(?,?,?,?)', batch)
        db.execute("INSERT INTO meta VALUES('cand_loaded',?)", (str(seq),))
        db.commit(); print('CAND total', seq, flush=True)
    if 'cand_indexed' not in done:
        t0 = time.time(); db.execute('CREATE INDEX IF NOT EXISTS cand_h ON cand(h, seq)'); db.commit()
        db.execute("INSERT OR REPLACE INTO meta VALUES('cand_indexed','1')"); db.commit()
        print('CAND index seconds', round(time.time()-t0,1), flush=True)
    if 'dup9m_done' not in done:
        t0 = time.time()
        db.execute(f"ATTACH 'file:{MAIN}/corpus.sqlite?mode=ro' AS main9m")
        db.execute('UPDATE cand SET dup9m=1 WHERE seq IN (SELECT c.seq FROM main9m.dedup d JOIN cand c ON c.h=d.h)')
        db.commit(); db.execute('DETACH main9m')
        db.execute("INSERT OR REPLACE INTO meta VALUES('dup9m_done','1')"); db.commit()
        print('DUP9M', db.execute('SELECT count(*) FROM cand WHERE dup9m=1').fetchone()[0],
              'seconds', round(time.time()-t0,1), flush=True)
    if 'dup_short_done' not in done:
        t0 = time.time()
        db.execute('''UPDATE cand SET dup_short=1 WHERE dup9m=0 AND seq NOT IN
                      (SELECT MIN(seq) FROM cand WHERE dup9m=0 GROUP BY h)''')
        db.commit()
        db.execute("INSERT OR REPLACE INTO meta VALUES('dup_short_done','1')"); db.commit()
        print('DUP_SHORT', db.execute('SELECT count(*) FROM cand WHERE dup_short=1').fetchone()[0],
              'seconds', round(time.time()-t0,1), flush=True)
    # alias BEIR: dup -> kept (9m ou primeiro curto mantido)
    if 'alias_done' not in done:
        t0 = time.time()
        db.execute('CREATE TABLE IF NOT EXISTS alias(doc_id TEXT PRIMARY KEY, kept_id TEXT, kept_layer TEXT)')
        db.execute(f"ATTACH 'file:{MAIN}/corpus.sqlite?mode=ro' AS main9m")
        db.execute('''INSERT OR IGNORE INTO alias SELECT c.doc_id, d.kept_id, 'main9m'
                      FROM cand c JOIN main9m.dedup d ON d.h=c.h
                      WHERE c.dup9m=1 AND c.source LIKE 'beir-%' ''')
        db.commit(); db.execute('DETACH main9m')
        db.execute('''INSERT OR IGNORE INTO alias SELECT c.doc_id, k.doc_id, 'shorts'
                      FROM cand c JOIN cand k ON k.h=c.h AND k.dup9m=0 AND k.dup_short=0
                      WHERE c.dup_short=1 AND c.source LIKE 'beir-%' ''')
        db.commit()
        db.execute("INSERT OR REPLACE INTO meta VALUES('alias_done','1')"); db.commit()
        print('ALIAS', db.execute('SELECT kept_layer,count(*) FROM alias GROUP BY 1').fetchall(),
              'seconds', round(time.time()-t0,1), flush=True)
    # indice FTS + shards por fonte, em ordem de prioridade
    db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(doc_id UNINDEXED, source UNINDEXED, split UNINDEXED, title, text)')
    db.commit()
    done = dict(db.execute('SELECT k,v FROM meta'))
    seq = 0; stats = {}
    for source, lic, sa, *_ in SOURCES:
        est = json.loads((CAND / f"{source}.stats.json").read_text())
        n_cand = est['candidates']
        kept = db.execute('SELECT count(*) FROM cand WHERE source=? AND dup9m=0 AND dup_short=0', (source,)).fetchone()[0]
        d9 = db.execute('SELECT count(*) FROM cand WHERE source=? AND dup9m=1', (source,)).fetchone()[0]
        ds = db.execute('SELECT count(*) FROM cand WHERE source=? AND dup_short=1', (source,)).fetchone()[0]
        stats[source] = dict(est, kept=kept, dup_contra_9m=d9, dup_entre_curtos=ds)
        if f'indexed:{source}' in done:
            print('INDEX cached', source, stats[source], flush=True); seq += n_cand; continue
        t0 = time.time()
        flags = [r[0] for r in db.execute(
            'SELECT (dup9m=0 AND dup_short=0) FROM cand WHERE seq>=? AND seq<? ORDER BY seq', (seq, seq+n_cand))]
        assert len(flags) == n_cand, (source, len(flags), n_cand)
        shard_tmp = OUT / f"shorts-{source}.jsonl.gz.tmp"
        batch = []
        with gzip.open(shard_tmp, 'wt', compresslevel=6) as fh, \
             gzip.open(CAND / f"{source}.jsonl.gz", 'rt') as fin:
            for keep, line in zip(flags, fin):
                if not keep: continue
                d = json.loads(line)
                fh.write(line)
                batch.append((d['doc_id'], source, d['split'], d['title'][:300], (d['title'] + ' ' + d['text'])[:4000]))
                if len(batch) >= 20000:
                    db.executemany('INSERT INTO fts(doc_id,source,split,title,text) VALUES(?,?,?,?,?)', batch); batch = []
        if batch: db.executemany('INSERT INTO fts(doc_id,source,split,title,text) VALUES(?,?,?,?,?)', batch)
        os.replace(shard_tmp, OUT / f"shorts-{source}.jsonl.gz")
        db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (f'indexed:{source}', str(kept)))
        db.commit()
        stats[source]['index_seconds'] = round(time.time()-t0, 1)
        print('INDEX', source, stats[source], flush=True)
        seq += n_cand
    (OUT / 'ingest-stats.json').write_text(json.dumps(stats, indent=1))
    print('DONE_INGEST', json.dumps({k: v['kept'] for k, v in stats.items()}), flush=True)
    db.close()

if __name__ == '__main__':
    phase = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if phase in ('extract', 'all'): phase_extract()
    if phase in ('dedup', 'all'): phase_dedup_index()
