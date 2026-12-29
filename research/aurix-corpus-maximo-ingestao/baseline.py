#!/usr/bin/env python3
import hashlib, json, re, sqlite3, time, zipfile
from pathlib import Path
ROOT=Path.home()/"workspace/aurix-corpus-maximo"
OUT=Path.home()/"workspace/aurix-corpus-maximo-ingestao"
TOKEN=re.compile(r'[a-z0-9]+')
SAMPLE={'hotpotqa':300,'dbpedia-entity':200,'arguana':200}

def load(name):
    with zipfile.ZipFile(ROOT/f'raw/beir/{name}.zip') as z:
        qname=[n for n in z.namelist() if n.endswith('queries.jsonl')][0]
        queries={}
        with z.open(qname) as f:
            for line in f:
                d=json.loads(line); queries[str(d['_id'])]=d.get('text','')
        rname=[n for n in z.namelist() if n.endswith('qrels/test.tsv')][0]
        qrels={}
        with z.open(rname) as f:
            next(f)
            for line in f:
                qid,docid,score=line.decode().strip().split('\t')
                if int(score)>0: qrels.setdefault(qid,[]).append(docid)
    return queries,qrels

def main():
    sealed=[]
    for name,n in SAMPLE.items():
        queries,qrels=load(name)
        cand=[qid for qid in qrels if qid in queries]
        cand.sort(key=lambda qid: hashlib.sha256(f'{name}:{qid}'.encode()).hexdigest())
        for qid in cand[:n]:
            sealed.append(dict(source=name,query_id=qid,query=queries[qid],
                               relevant=[f'beir-{name}:{d}' for d in qrels[qid]]))
    blob=json.dumps(sealed,ensure_ascii=False,sort_keys=True)
    (OUT/'fresh-sealed.json').write_text(blob)
    seal=hashlib.sha256(blob.encode()).hexdigest()
    (OUT/'fresh-sealed.sha256').write_text(seal+'\n')
    print('sealed',len(sealed),seal,flush=True)

    db=sqlite3.connect(OUT/'corpus.sqlite')
    db.execute('PRAGMA cache_size=-2000000')
    db.execute('CREATE INDEX IF NOT EXISTS dedup_kept_idx ON dedup(kept_id)')
    db.commit()
    alias=dict(db.execute('SELECT doc_id,kept_id FROM alias'))
    present=set()
    # coverage check via fts doc_id lookup per relevant (700 queries, few rels)
    results={}
    for name in SAMPLE:
        cases=[c for c in sealed if c['source']==name]
        r10=r30=mrr=0; covered=0; rel_total=0; t0=time.time()
        for c in cases:
            rel=set(alias.get(d,d) for d in c['relevant'])
            rel_total+=len(rel)
            for d in rel:
                if db.execute('SELECT 1 FROM dedup WHERE kept_id=? LIMIT 1',(d,)).fetchone():
                    covered+=1
            terms=list(dict.fromkeys(TOKEN.findall(c['query'].lower())))[:32]
            if not terms: continue
            match=' OR '.join(f'"{t}"' for t in terms)
            rows=db.execute('SELECT doc_id FROM fts WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT 31',(match,)).fetchall()
            ranked=[r[0] for r in rows]
            if name=='arguana':
                ranked=[d for d in ranked if d!=f"beir-arguana:{c['query_id']}"][:30]
            else:
                ranked=ranked[:30]
            hits=[i for i,d in enumerate(ranked) if d in rel]
            if hits and hits[0]<10: r10+=1; mrr+=1/(hits[0]+1)
            if hits: r30+=1
        results[name]=dict(n=len(cases),recall10=r10,recall30=r30,
            recall10_rate=round(r10/len(cases),4),recall30_rate=round(r30/len(cases),4),
            mrr10=round(mrr/len(cases),4),relevant_covered=covered,relevant_total=rel_total,
            seconds=round(time.time()-t0,1))
        print(name,results[name],flush=True)
    tot_n=sum(v['n'] for v in results.values())
    results['pooled']=dict(n=tot_n,
        recall10=sum(v['recall10'] for v in results.values()),
        recall30=sum(v['recall30'] for v in results.values()))
    results['pooled']['recall10_rate']=round(results['pooled']['recall10']/tot_n,4)
    results['pooled']['recall30_rate']=round(results['pooled']['recall30']/tot_n,4)
    results['seal_sha256']=seal
    (OUT/'baseline.json').write_text(json.dumps(results,indent=1))
    print('BASELINE',json.dumps(results,indent=1))

if __name__=='__main__':
    main()
