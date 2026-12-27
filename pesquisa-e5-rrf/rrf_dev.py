#!/usr/bin/env python3
"""RRF BM25+e5 dev harness. No downloads, no sealed lot.

Input JSONL per dataset, one query per line:
{"qid":"...","relevant":["doc1"],"bm25":["doc2"],"e5":["doc1"],"absent":false}
For absent queries relevant=[] and absent=true; rankings should already apply
the production abstention threshold (empty ranking = abstained).
"""
import argparse, json, math, random, statistics, sys
from pathlib import Path

def load(path):
    rows=[]
    for i,line in enumerate(Path(path).read_text().splitlines(),1):
        if not line.strip(): continue
        r=json.loads(line)
        for k in ("qid","relevant","bm25","e5"):
            if k not in r: raise ValueError(f"{path}:{i} missing {k}")
        r.setdefault("absent", not r["relevant"])
        rows.append(r)
    if not rows: raise ValueError(f"{path}: empty")
    return rows

def rrf(row,w_e5,k=60):
    score={}
    for rank,doc in enumerate(row["bm25"],1): score[doc]=score.get(doc,0)+(1-w_e5)/(k+rank)
    for rank,doc in enumerate(row["e5"],1): score[doc]=score.get(doc,0)+w_e5/(k+rank)
    return [d for d,_ in sorted(score.items(),key=lambda x:(-x[1],x[0]))]

def hit(ranking,relevant,cut): return float(bool(set(ranking[:cut]) & set(relevant)))
def rr(ranking,relevant):
    rel=set(relevant)
    for i,d in enumerate(ranking,1):
        if d in rel: return 1/i
    return 0.0

def metrics(rows,method,cut,w=0.5):
    present=[r for r in rows if not r["absent"]]; absent=[r for r in rows if r["absent"]]
    def rank(r): return r[method] if method in ("bm25","e5") else rrf(r,w)
    return {
      "n":len(rows),"n_present":len(present),"n_absent":len(absent),
      f"hit@{cut}":statistics.fmean(hit(rank(r),r["relevant"],cut) for r in present) if present else None,
      f"hits@{cut}":int(sum(hit(rank(r),r["relevant"],cut) for r in present)),
      "mrr":statistics.fmean(rr(rank(r),r["relevant"]) for r in present) if present else None,
      # absent regression: fraction of absent queries returning anything in top-cut
      f"absent_return@{cut}":statistics.fmean(float(bool(rank(r)[:cut])) for r in absent) if absent else None,
    }

def paired_ci(rows,cut,w,seed=20261226,iters=10000):
    present=[r for r in rows if not r["absent"]]
    deltas=[hit(rrf(r,w),r["relevant"],cut)-hit(r["bm25"],r["relevant"],cut) for r in present]
    if not deltas: return None
    rng=random.Random(seed); boots=[]
    for _ in range(iters):
        boots.append(statistics.fmean(rng.choice(deltas) for _ in deltas))
    boots.sort()
    return {"delta_hit":statistics.fmean(deltas),"ci95":[boots[int(.025*iters)],boots[int(.975*iters)-1]],"n":len(deltas)}

def tune(rows,cut):
    grid=[i/20 for i in range(21)]
    scored=[]
    for w in grid:
        m=metrics(rows,"rrf",cut,w); b=metrics(rows,"bm25",cut)
        absent_pen=0 if m[f"absent_return@{cut}"] is None else max(0,m[f"absent_return@{cut}"]-(b[f"absent_return@{cut}"] or 0))
        scored.append((m[f"hit@{cut}"]-absent_pen,m["mrr"],-absent_pen,w,m))
    return max(scored)[3]

def errors(rows,cut,w):
    out={"both_hit":[],"bm25_only":[],"e5_only":[],"neither":[],"rrf_lost_bm25":[],"rrf_gained":[]}
    for r in rows:
        if r["absent"]: continue
        b=hit(r["bm25"],r["relevant"],cut); e=hit(r["e5"],r["relevant"],cut); f=hit(rrf(r,w),r["relevant"],cut)
        out["both_hit" if b and e else "bm25_only" if b else "e5_only" if e else "neither"].append(r["qid"])
        if b and not f: out["rrf_lost_bm25"].append(r["qid"])
        if f and not b: out["rrf_gained"].append(r["qid"])
    return {k:{"n":len(v),"qids":v} for k,v in out.items()}

def evaluate(name,rows,cut,w):
    return {"dataset":name,"cut":cut,"w_e5":w,
      "bm25":metrics(rows,"bm25",cut),"e5":metrics(rows,"e5",cut),"rrf":metrics(rows,"rrf",cut,w),
      "rrf_vs_bm25":paired_ci(rows,cut,w),"errors":errors(rows,cut,w)}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--quati"); ap.add_argument("--belebele")
    ap.add_argument("--quati-cut",type=int,default=3); ap.add_argument("--belebele-cut",type=int,default=10)
    ap.add_argument("--out",default="resultados-rrf-dev.json"); a=ap.parse_args()
    missing=[n for n,p in (("quati",a.quati),("belebele",a.belebele)) if not p or not Path(p).exists()]
    if missing:
        print(json.dumps({"status":"TRAVA_DADOS_AUSENTES","missing":missing,
          "needed":"rankings JSONL bm25/e5 por query; nenhum download executado"},ensure_ascii=False)); return 2
    q,b=load(a.quati),load(a.belebele)
    w_q=tune(q,a.quati_cut); w_b=tune(b,a.belebele_cut)
    # explicit cross-validation: tune on one, validate on the other, both ways
    result={"status":"DEV_SEM_LOTE_SELADO",
      "split_rule":"peso ajustado num conjunto e validado no outro, nos dois sentidos",
      "tune_quati_validate_belebele":{"w_e5":w_q,"validation":evaluate("belebele",b,a.belebele_cut,w_q)},
      "tune_belebele_validate_quati":{"w_e5":w_b,"validation":evaluate("quati",q,a.quati_cut,w_b)},
      "in_sample":{"quati":evaluate("quati",q,a.quati_cut,w_q),"belebele":evaluate("belebele",b,a.belebele_cut,w_b)}}
    vals=[result["tune_quati_validate_belebele"]["validation"],result["tune_belebele_validate_quati"]["validation"]]
    consistent=all(v["rrf_vs_bm25"] and v["rrf_vs_bm25"]["delta_hit"]>0 for v in vals)
    absent_ok=all((v["rrf"][f"absent_return@{v['cut']}"] or 0)<=(v["bm25"][f"absent_return@{v['cut']}"] or 0)+0.02 for v in vals)
    result["freeze_candidate"]=bool(consistent and absent_ok)
    result["freeze_rule"]="ganho RRF>BM25 nos dois sentidos cross-dataset e regressao absent <=2pp"
    Path(a.out).write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2)); return 0
if __name__=="__main__": sys.exit(main())
