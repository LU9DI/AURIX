#!/usr/bin/env python3
"""Sinal adicional absent: lexical/BM25 + verificador de opcoes (dev, sem push).

Features por (pergunta, corpus presente/ausente): e5 top1/margens/z/entropia,
BM25 do top1 e5, rank BM25 do top1, overlap lexical/numeros/proprios, e
(separado) similaridade opcoes MC x passagem top1. Regressao logistica numpy,
split por link, tune numa metade valida na outra, dois sentidos.
Gate: precisao>=95% e deteccao>=90% na validacao.
"""

import argparse
import collections
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path
import numpy as np
from absent_real import embed_factory, abstention, tune_tau, PT


def norm_toks(t):
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def bm25_scores(qtoks, docs, df, avgdl, N):
    scores = np.zeros(N)
    for tok in set(qtoks):
        if tok not in df:
            continue
        idf = math.log(1 + (N - df[tok] + 0.5) / (df[tok] + 0.5))
        for i, d in enumerate(docs):
            tf = d.get(tok, 0)
            if tf:
                dl = sum(d.values())
                scores[i] += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * dl / avgdl))
    return scores


def feats(s, bs, qtoks, top_doc_toks, opt_sims):
    ss = np.sort(s)[::-1]
    top = int(np.argmax(s))
    brank = int((bs > bs[top]).sum()) + 1
    qset = {t for t in qtoks if len(t) > 2 and t not in PT}
    dset = set(top_doc_toks)
    nums = {t for t in qtoks if t.isdigit()}
    p = np.exp((ss[:10] - ss[0]) / 0.02)
    p /= p.sum()
    base = [
        ss[0],
        ss[0] - ss[1],
        ss[0] - ss[1:10].mean(),
        (ss[0] - s.mean()) / s.std(),
        float(-(p * np.log(p + 1e-12)).sum()),
        bs[top],
        bs.max(),
        1.0 / brank,
        len(qset & dset) / max(1, len(qset)),
        len(nums & dset),
        len({t[:4] for t in qset} & {t[:4] for t in dset}) / max(1, len(qset)),
    ]
    opt = [opt_sims.max(), np.sort(opt_sims)[::-1][0] - np.sort(opt_sims)[::-1][1], opt_sims.mean()]
    return base, opt


def logreg(Xtr, ytr, Xte, l2=1.0, iters=500):
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
    Xtr = np.c_[np.ones(len(Xtr)), (Xtr - mu) / sd]
    Xte = np.c_[np.ones(len(Xte)), (Xte - mu) / sd]
    w = np.zeros(Xtr.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Xtr @ w))
        g = Xtr.T @ (p - ytr) / len(ytr) + l2 * np.r_[0, w[1:]] / len(ytr)
        w -= 0.5 * g
    return 1 / (1 + np.exp(-Xte @ w)), 1 / (1 + np.exp(-Xtr @ w))


def auc(scores, y):  # scores altos = presente
    order = np.argsort(scores)
    ranks = np.empty(len(scores))
    ranks[order] = np.arange(1, len(scores) + 1)
    pos = y == 0
    return float((ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum()))


def evaluate(X, y, half, name):
    out = {}
    for th in (0, 1):
        tr, te = half == th, half != th
        p_te, p_tr = logreg(X[tr], y[tr], X[te])
        p_te, p_tr = 1 - p_te, 1 - p_tr  # logreg estima P(absent); conf = P(presente)
        tau = tune_tau([(float(c), bool(a)) for c, a in zip(p_tr, y[tr])])
        val = abstention([(float(c), bool(a)) for c, a in zip(p_te, y[te])], tau)
        # teto oraculo: melhor precisao com deteccao>=90% na validacao
        pairs = [(float(c), bool(a)) for c, a in zip(p_te, y[te])]
        cand = [abstention(pairs, t) for t in sorted({c for c, _ in pairs})]
        cand = [c for c in cand if (c["detection"] or 0) >= 0.90 and c["precision"] is not None]
        val["false_accept_rate"] = 1 - (val["detection"] or 0)
        val["auc_present"] = auc(p_te, y[te])
        val["oracle_max_precision_det90"] = max((c["precision"] for c in cand), default=None)
        out[f"tune{th}"] = val
    out["gate_pass"] = all(
        (v["precision"] or 0) >= 0.95 and (v["detection"] or 0) >= 0.95
        for k, v in out.items()
        if k.startswith("tune")
    )
    return {name: out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", default=str(Path.home() / "workspace/aurix-e5-night"))
    ap.add_argument("--out", default="resultados-absent-signal.json")
    a = ap.parse_args()
    night = Path(a.night)
    embed = embed_factory(night / "model")
    por = [json.loads(ln) for ln in open(night / "data/data/por_Latn.jsonl")]
    eng = [json.loads(ln) for ln in open(night / "data/data/eng_Latn.jsonl")]
    passages = {}
    for r in eng:
        passages[r["link"]] = r["flores_passage"]
    links = list(passages)
    lidx = {lk: i for i, lk in enumerate(links)}
    dv = embed([passages[ln] for ln in links], "passage: ")
    qv = embed([r["question"] for r in por], "query: ")
    opts = [r[f"mc_answer{i}"] for r in por for i in range(1, 5)]
    ov = embed(opts, "query: ").reshape(len(por), 4, -1)
    sims = qv @ dv.T
    doc_toks = [norm_toks(passages[ln]) for ln in links]
    docs = [collections.Counter(t) for t in doc_toks]
    df = collections.Counter()
    for d in docs:
        df.update(d.keys())
    avgdl = np.mean([len(t) for t in doc_toks])
    Xb, Xo, y, half = [], [], [], []
    for i, r in enumerate(por):
        rel = lidx[r["link"]]
        qtoks = norm_toks(r["question"])
        bs_all = bm25_scores(qtoks, docs, df, avgdl, len(links))
        h = int(hashlib.sha256(r["link"].encode()).hexdigest(), 16) % 2
        for absent in (False, True):
            mask = np.ones(len(links), bool)
            if absent:
                mask[rel] = False
            s = np.where(mask, sims[i], -9)
            bs = np.where(mask, bs_all, -9)
            top = int(np.argmax(s))
            opt_sims = ov[i] @ dv[top]
            b, o = feats(s[mask], bs[mask], qtoks, doc_toks[top], opt_sims)
            Xb.append(b)
            Xo.append(o)
            y.append(int(absent))
            half.append(h)
    Xb, Xo, y, half = map(np.array, (Xb, Xo, y, half))
    result = {
        "status": "DEV_SEM_LOTE_SELADO",
        "n": len(y),
        "gate": "GPT: precisao>=95 deteccao>=95 falsos_aceites<=5% lote inedito (validacao split por link, dois sentidos)",
        "features_base": "e5 top1/margens/z/entropia + BM25 top1/max/rank + overlap lexical/numeros/cognatos",
        "features_opt": "sim opcoes MC x passagem top1 (max/margem/media) - usa opcoes, nao so pergunta",
    }
    result.update(evaluate(Xb, y, half, "lexical_bm25_e5"))
    result.update(evaluate(np.c_[Xb, Xo], y, half, "lexical_bm25_e5_opcoes"))
    result.update(evaluate(Xo, y, half, "so_opcoes"))
    result["verdict"] = (
        "PASS_ABSENT"
        if any(v["gate_pass"] for v in result.values() if isinstance(v, dict) and "gate_pass" in v)
        else "FAIL_ABSENT"
    )
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
