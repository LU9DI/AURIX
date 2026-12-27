import json
import random
import statistics
from pathlib import Path

OUT = Path(__file__).parent


def load(n):
    return [json.loads(line) for line in open(OUT / n)]


def rrf(r, w, k=60):
    s = {}
    for rank, d in enumerate(r["bm25"], 1):
        s[d] = s.get(d, 0) + (1 - w) / (k + rank)
    for rank, d in enumerate(r["e5"], 1):
        s[d] = s.get(d, 0) + w / (k + rank)
    return [d for d, _ in sorted(s.items(), key=lambda x: (-x[1], x[0]))]


def hit(rank, rel, c):
    return float(bool(set(rank[:c]) & set(rel)))


def mrr(rank, rel):
    for i, d in enumerate(rank, 1):
        if d in rel:
            return 1 / i
    return 0


def metrics(rows, method, cut, w=0.5):
    pres = [r for r in rows if not r["absent"]]

    def rank(r):
        return r[method] if method in ("bm25", "e5") else rrf(r, w)

    return {
        "n_present": len(pres),
        "hits": int(sum(hit(rank(r), r["relevant"], cut) for r in pres)),
        "hit": statistics.fmean(hit(rank(r), r["relevant"], cut) for r in pres),
        "mrr": statistics.fmean(mrr(rank(r), r["relevant"]) for r in pres),
    }


def tune(rows, cut):
    return max(
        (metrics(rows, "rrf", cut, w)["hit"], metrics(rows, "rrf", cut, w)["mrr"], w)
        for w in [i / 20 for i in range(21)]
    )[2]


def ci(rows, cut, w):
    pres = [r for r in rows if not r["absent"]]
    d = [hit(rrf(r, w), r["relevant"], cut) - hit(r["bm25"], r["relevant"], cut) for r in pres]
    rng = random.Random(20261227)
    b = sorted(statistics.fmean(rng.choice(d) for _ in d) for _ in range(10000))
    return {"delta": statistics.fmean(d), "ci95": [b[250], b[9749]]}


def errors(rows, cut, w):
    out = {"both": 0, "bm25_only": 0, "e5_only": 0, "neither": 0, "rrf_gained": 0, "rrf_lost": 0}
    for r in rows:
        if r["absent"]:
            continue
        b = hit(r["bm25"], r["relevant"], cut)
        e = hit(r["e5"], r["relevant"], cut)
        f = hit(rrf(r, w), r["relevant"], cut)
        out["both" if b and e else "bm25_only" if b else "e5_only" if e else "neither"] += 1
        if f and not b:
            out["rrf_gained"] += 1
        if b and not f:
            out["rrf_lost"] += 1
    return out


def ev(name, rows, cut, w):
    return {
        "dataset": name,
        "cut": cut,
        "w_e5": w,
        "bm25": metrics(rows, "bm25", cut),
        "e5": metrics(rows, "e5", cut),
        "rrf": metrics(rows, "rrf", cut, w),
        "rrf_vs_bm25": ci(rows, cut, w),
        "errors": errors(rows, cut, w),
    }


q, b = load("quati.jsonl"), load("belebele.jsonl")
wq, wb = tune(q, 3), tune(b, 10)
res = {
    "status": "DEV_SEM_LOTE_SELADO",
    "protocol": "Quati 1M qrels judged-pool rerank hit@3; Belebele por question -> eng passages (488) hit@10; e5-small ONNX O4 query/passage prefixes; BM25 local",
    "tune_quati_validate_belebele": ev("belebele", b, 10, wq),
    "tune_belebele_validate_quati": ev("quati", q, 3, wb),
    "in_sample": {"quati": ev("quati", q, 3, wq), "belebele": ev("belebele", b, 10, wb)},
}
vals = [res["tune_quati_validate_belebele"], res["tune_belebele_validate_quati"]]
res["freeze_candidate"] = all(v["rrf_vs_bm25"]["delta"] > 0 for v in vals)
res["freeze_rule"] = (
    "ganho RRF>BM25 cross-dataset nos dois sentidos; absent N/A (sem consultas ausentes nos dois protocolos)"
)
(OUT / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
print(json.dumps(res, ensure_ascii=False, indent=2))
