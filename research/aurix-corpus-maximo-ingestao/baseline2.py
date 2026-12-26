#!/usr/bin/env python3
import hashlib, json, re, sqlite3, time
from multiprocessing import Pool
from pathlib import Path
OUT=Path.home()/"workspace/aurix-corpus-maximo-ingestao"
TOKEN=re.compile(r'[a-z0-9]+')
STOP=set('the of and a an in to is was for on with as by at from or be are were it its this that these those which who whom what when where why how do does did can could should would may might not no yes if then than so such into about between through after before during each other some any all'.split())
_alias=None; _db=None
def init(alias):
    global _alias,_db
    _alias=alias
    _db=sqlite3.connect(OUT/'corpus.sqlite')
    _db.execute('PRAGMA cache_size=-1000000')
def work(c):
    rel=set(_alias.get(d,d) for d in c['relevant'])
    covered=sum(1 for d in rel if _db.execute('SELECT 1 FROM dedup WHERE kept_id=? LIMIT 1',(d,)).fetchone())
    terms=[t for t in dict.fromkeys(TOKEN.findall(c['query'].lower())) if t not in STOP][:16]
    if not terms:
        return dict(source=c['source'],r10=0,r30=0,mrr=0,covered=covered,rel=len(rel))
    match=' OR '.join(f'"{t}"' for t in terms)
    rows=_db.execute('SELECT doc_id FROM fts WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT 31',(match,)).fetchall()
    ranked=[r[0] for r in rows]
    if c['source']=='arguana':
        ranked=[d for d in ranked if d!=f"beir-arguana:{c['query_id']}"][:30]
    else:
        ranked=ranked[:30]
    hits=[i for i,d in enumerate(ranked) if d in rel]
    return dict(source=c['source'],
        r10=1 if hits and hits[0]<10 else 0,
        r30=1 if hits else 0,
        mrr=(1/(hits[0]+1) if hits and hits[0]<10 else 0),
        covered=covered,rel=len(rel))
def main():
    sealed=json.loads((OUT/'fresh-sealed.json').read_text())
    seal=hashlib.sha256((OUT/'fresh-sealed.json').read_bytes()).hexdigest()
    print('sealed',len(sealed),seal,flush=True)
    db=sqlite3.connect(OUT/'corpus.sqlite')
    alias=dict(db.execute('SELECT doc_id,kept_id FROM alias'))
    db.close()
    t0=time.time(); results={}
    with Pool(4,initializer=init,initargs=(alias,)) as pool:
        for i,r in enumerate(pool.imap_unordered(work,sealed,chunksize=4)):
            s=results.setdefault(r['source'],dict(n=0,recall10=0,recall30=0,mrr=0.0,covered=0,rel=0))
            s['n']+=1; s['recall10']+=r['r10']; s['recall30']+=r['r30']; s['mrr']+=r['mrr']
            s['covered']+=r['covered']; s['rel']+=r['rel']
            if (i+1)%50==0: print(i+1,round(time.time()-t0,1),flush=True)
    out={}
    for name,s in results.items():
        out[name]=dict(n=s['n'],recall10=s['recall10'],recall30=s['recall30'],
            recall10_rate=round(s['recall10']/s['n'],4),recall30_rate=round(s['recall30']/s['n'],4),
            mrr10=round(s['mrr']/s['n'],4),relevant_covered=s['covered'],relevant_total=s['rel'])
    tot=sum(v['n'] for v in out.values())
    out['pooled']=dict(n=tot,recall10=sum(v['recall10'] for v in out.values()),
        recall30=sum(v['recall30'] for v in out.values()))
    out['pooled']['recall10_rate']=round(out['pooled']['recall10']/tot,4)
    out['pooled']['recall30_rate']=round(out['pooled']['recall30']/tot,4)
    out['seal_sha256']=seal; out['seconds']=round(time.time()-t0,1)
    out['amendment']='stopwords removed, max16 terms, 4 workers; declared before scoring'
    (OUT/'baseline.json').write_text(json.dumps(out,indent=1))
    print('BASELINE',json.dumps(out,indent=1),flush=True)
if __name__=='__main__':
    main()
