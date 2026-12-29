#!/usr/bin/env python3
import bz2, gzip, hashlib, json, os, re, sqlite3, sys, time, unicodedata, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path.home()/"workspace/aurix-corpus-maximo"
OUT = Path.home()/"workspace/aurix-corpus-maximo-ingestao"
SECRET = re.compile(r'(?i)(api[_-]?key|secret|password|passwd|private[_-]?key|bearer\s+[a-z0-9._-]{16,}|ghp_[a-z0-9]{20,}|sk-[a-z0-9]{20,})')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
NONALNUM = re.compile(r'[^a-z0-9]+')
TOKEN = re.compile(r'[a-z0-9]+')

def norm(t):
    t = unicodedata.normalize('NFKC', t or '').lower()
    return NONALNUM.sub(' ', t).strip()
def clean(t):
    return re.sub(r'\s+',' ', EMAIL.sub('[email]', t or '')).strip()
def split_of(topic):
    h = int(hashlib.sha256(topic.encode()).hexdigest()[:8],16)%100
    return 'train' if h<80 else ('calib' if h<90 else 'fresh')
def wikitext_clean(t):
    t = re.sub(r'\{\{[^{}]*\}\}',' ',t or '')
    t = re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]',r'\1',t)
    t = re.sub(r"'''?|\[https?://\S+ ([^\]]*)\]|<[^>]+>|==+|__\w+__",r'\1',t)
    return clean(t)

# adapters yield (doc_id,title,text,topic)
def beir(name):
    with zipfile.ZipFile(ROOT/f'raw/beir/{name}.zip') as z:
        fn=[n for n in z.namelist() if n.endswith('corpus.jsonl')][0]
        with z.open(fn) as f:
            for line in f:
                d=json.loads(line)
                yield f"beir-{name}:{d['_id']}", d.get('title',''), d.get('text',''), (d.get('title') or str(d['_id']))[:80]
def openalex():
    with gzip.open(ROOT/'processed/openalex-en-abstracts.jsonl.gz','rt') as f:
        for line in f:
            d=json.loads(line)
            yield f"openalex:{d.get('id','')}", d.get('title',''), d.get('abstract',''), (d.get('title') or '')[:80]
def squad():
    for part in ['train-v2.0.json','dev-v2.0.json']:
        data=json.loads((ROOT/f'raw/squad/{part}').read_text())
        for art in data['data']:
            for i,p in enumerate(art['paragraphs']):
                yield f"squad:{art['title']}#p{i}", art['title'], p['context'], art['title']
def wikimedia(proj):
    path=ROOT/f'raw/wikimedia/{proj}-latest-pages-articles.xml.bz2'
    with bz2.open(path,'rb') as f:
        for _,el in ET.iterparse(f,events=('end',)):
            if el.tag.endswith('}page'):
                ns=el.findtext('.//{*}ns'); title=el.findtext('.//{*}title') or ''
                txt=el.findtext('.//{*}text') or ''
                if ns=='0' and not txt.upper().startswith('#REDIRECT'):
                    yield f"{proj}:{title}", title, wikitext_clean(txt[:60000]), title
                el.clear()
def markdown(repo, sub=''):
    base=ROOT/'raw/docs'/repo/sub
    for p in sorted(base.rglob('*.md')):
        try: txt=p.read_text(errors='ignore')
        except Exception: continue
        yield f"docs-{repo}:{p.relative_to(base)}", p.stem, clean(txt), str(p.parent)

SOURCES=[
 ('wikimedia-simplewiki','CC BY-SA 4.0',True,lambda: wikimedia('simplewiki')),
 ('wikimedia-enwikibooks','CC BY-SA 4.0',True,lambda: wikimedia('enwikibooks')),
 ('wikimedia-enwikiquote','CC BY-SA 4.0',True,lambda: wikimedia('enwikiquote')),
 ('wikimedia-enwikiversity','CC BY-SA 4.0',True,lambda: wikimedia('enwikiversity')),
 ('wikimedia-enwikivoyage','CC BY-SA 4.0',True,lambda: wikimedia('enwikivoyage')),
 ('wikimedia-enwikinews','CC BY 2.5',False,lambda: wikimedia('enwikinews')),
 ('beir-hotpotqa','CC BY-SA 4.0',True,lambda: beir('hotpotqa')),
 ('beir-dbpedia-entity','CC BY-SA 3.0',True,lambda: beir('dbpedia-entity')),
 ('beir-arguana','CC BY-SA 4.0',True,lambda: beir('arguana')),
 ('openalex','CC0 1.0',False,openalex),
 ('squad','CC BY-SA 4.0',True,squad),
 ('docs-mdn','CC BY-SA 2.5',True,lambda: markdown('mdn-content')),
 ('docs-kubernetes','CC BY 4.0',False,lambda: markdown('kubernetes-website')),
 ('docs-rust-book','MIT/Apache-2.0',False,lambda: markdown('rust-book')),
 ('docs-github','CC BY 4.0',False,lambda: markdown('github-docs','content')),
]

def main():
    t0=time.time()
    OUT.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(OUT/'corpus.sqlite')
    db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-2000000;')
    db.execute('CREATE TABLE IF NOT EXISTS dedup(h BLOB PRIMARY KEY, kept_id TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS alias(doc_id TEXT PRIMARY KEY, kept_id TEXT)')
    db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(doc_id UNINDEXED, source UNINDEXED, split UNINDEXED, title, text)')
    stats={}
    shard_i=0; in_shard=0
    fh=gzip.open(OUT/f'docs-{shard_i:05d}.jsonl.gz','wt')
    batch=[]
    def flush():
        nonlocal batch
        if batch:
            db.executemany('INSERT INTO fts(doc_id,source,split,title,text) VALUES(?,?,?,?,?)',batch)
            batch=[]; db.commit()
    total_kept=0
    for source,lic,sa,gen in SOURCES:
        st=dict(seen=0,kept=0,dup=0,short=0,secret=0,splits={})
        ts=time.time()
        for doc_id,title,text,topic in gen():
            st['seen']+=1
            text=clean(text)
            if len(text)<200: st['short']+=1; continue
            if SECRET.search(text): st['secret']+=1; continue
            h=hashlib.sha256(norm(title+' '+text).encode()).digest()
            cur=db.execute('INSERT OR IGNORE INTO dedup VALUES(?,?)',(h,doc_id))
            if cur.rowcount==0:
                st['dup']+=1
                if source.startswith('beir-'):
                    kept=db.execute('SELECT kept_id FROM dedup WHERE h=?',(h,)).fetchone()[0]
                    db.execute('INSERT OR IGNORE INTO alias VALUES(?,?)',(doc_id,kept))
                continue
            split=split_of(topic or doc_id)
            st['splits'][split]=st['splits'].get(split,0)+1
            rec=dict(doc_id=doc_id,source=source,license=lic,share_alike=sa,title=title,
                     text=text[:20000],topic=topic,split=split,sha256=h.hex())
            fh.write(json.dumps(rec,ensure_ascii=False)+'\n')
            batch.append((doc_id,source,split,title[:300],(title+' '+text)[:4000]))
            if len(batch)>=10000: flush()
            st['kept']+=1; total_kept+=1; in_shard+=1
            if in_shard>=250000:
                fh.close(); shard_i+=1; in_shard=0
                fh=gzip.open(OUT/f'docs-{shard_i:05d}.jsonl.gz','wt')
        flush(); db.commit()
        st['seconds']=round(time.time()-ts,1)
        stats[source]=st
        print(source,st,'elapsed',round(time.time()-t0,1),flush=True)
        (OUT/'stats.json').write_text(json.dumps(stats,indent=1))
    fh.close(); flush(); db.commit()
    manifest=dict(total_kept=total_kept,shards=shard_i+1,stats=stats,
        quarantine_excluded=['beir-fever','beir-nq'],conditional_excluded=['gutenberg'],
        partial_excluded=['enwiki','enwiktionary','enwikisource'],
        text_trunc=20000,index_trunc=4000,seconds=round(time.time()-t0,1))
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=1))
    print('DONE',json.dumps(manifest)[:2000],flush=True)
    db.close()

if __name__=='__main__':
    main()
