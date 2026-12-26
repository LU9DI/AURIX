#!/usr/bin/env python3
# Resume after service restart killed run.py during OpenAlex.
# Dedup table already contains pre-kill kept hashes: rerunning OpenAlex from
# start counts those as dup and does not reinsert into FTS. Stats for openalex
# therefore understate kept / overstate dup by the pre-kill kept amount;
# final total_kept comes from dedup table count. Declared in REPORT.
import gzip, hashlib, json, sqlite3, time
from pathlib import Path
import run as R

OUT=R.OUT
# salvage truncated shard29 readable lines
src=OUT/'docs-00029.jsonl.gz'; dst=OUT/'docs-00029-salvaged.jsonl.gz'
n=0
with gzip.open(dst,'wt') as out:
    try:
        with gzip.open(src,'rt') as f:
            for line in f:
                out.write(line); n+=1
    except Exception as e:
        print('salvage stop',e)
print('salvaged lines',n,flush=True)

stats=json.loads((OUT/'stats.json').read_text())
db=sqlite3.connect(OUT/'corpus.sqlite')
db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-2000000;')
shard_i=30; in_shard=0
fh=gzip.open(OUT/f'docs-{shard_i:05d}.jsonl.gz','wt')
batch=[]
def flush():
    global batch
    if batch:
        db.executemany('INSERT INTO fts(doc_id,source,split,title,text) VALUES(?,?,?,?,?)',batch)
        batch=[]; db.commit()
t0=time.time()
for source,lic,sa,gen in R.SOURCES[9:]:  # openalex onward
    st=dict(seen=0,kept=0,dup=0,short=0,secret=0,splits={},resume=True)
    ts=time.time()
    for doc_id,title,text,topic in gen():
        st['seen']+=1
        text=R.clean(text)
        if len(text)<200: st['short']+=1; continue
        if R.SECRET.search(text): st['secret']+=1; continue
        h=hashlib.sha256(R.norm(title+' '+text).encode()).digest()
        cur=db.execute('INSERT OR IGNORE INTO dedup VALUES(?,?)',(h,doc_id))
        if cur.rowcount==0:
            st['dup']+=1
            if source.startswith('beir-'):
                kept=db.execute('SELECT kept_id FROM dedup WHERE h=?',(h,)).fetchone()[0]
                db.execute('INSERT OR IGNORE INTO alias VALUES(?,?)',(doc_id,kept))
            continue
        split=R.split_of(topic or doc_id)
        st['splits'][split]=st['splits'].get(split,0)+1
        rec=dict(doc_id=doc_id,source=source,license=lic,share_alike=sa,title=title,
                 text=text[:20000],topic=topic,split=split,sha256=h.hex())
        fh.write(json.dumps(rec,ensure_ascii=False)+'\n')
        batch.append((doc_id,source,split,title[:300],(title+' '+text)[:4000]))
        if len(batch)>=10000: flush()
        st['kept']+=1; in_shard+=1
        if in_shard>=250000:
            fh.close(); shard_i+=1; in_shard=0
            fh=gzip.open(OUT/f'docs-{shard_i:05d}.jsonl.gz','wt')
    flush(); db.commit()
    st['seconds']=round(time.time()-ts,1)
    stats[source]=st
    print(source,st,'elapsed',round(time.time()-t0,1),flush=True)
    (OUT/'stats.json').write_text(json.dumps(stats,indent=1))
fh.close(); flush(); db.commit()
total=db.execute('SELECT count(*) FROM dedup').fetchone()[0]
manifest=dict(total_kept_dedup_count=total,shards_last_index=shard_i,stats=stats,
    quarantine_excluded=['beir-fever','beir-nq'],conditional_excluded=['gutenberg'],
    partial_excluded=['enwiki','enwiktionary','enwikisource'],
    text_trunc=20000,index_trunc=4000,
    incident='service restart killed run.py during openalex; resumed via resume.py, pre-kill openalex kept counted as dup in resume stats, shard29 truncated with salvaged copy docs-00029-salvaged.jsonl.gz')
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=1))
print('DONE total_kept',total,flush=True)
db.close()
