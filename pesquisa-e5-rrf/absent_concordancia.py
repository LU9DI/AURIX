#!/usr/bin/env python3
"""Seletor de abstencao calibrado por risco, independente do score E5 (dev).

Slice GPT 27/12/2026 apos FAIL_ABSENT do score E5 (precisao 69/deteccao 83)
e do verificador/cross-encoder adicional: sinais internos que NAO usam o
score E5 -- concordancia entre recuperadores (BM25 x E5: overlap, RBO,
cross-ranks), margem do RRF (score de fusao por rank, nao cosine), evidência
documental lexical (so Belebele: textos locais; Quati sem textos do pool),
consistencia do reranking (estabilidade do top1 ao variar w_e5), calibracao
por idioma/categoria (percentil das features dentro do conjunto) e regra
fail-closed (so aceita com concordancia forte).

Absent construido: relevante(s) removido(s) dos rankings BM25/E5 (ordem do
restante preservada; equivale a corpus sem a resposta p/ features de rank).
Presente: rankings originais. Pares balanceados 1:1. Ajuste num conjunto,
validacao no outro (Quati<->Belebele, dois sentidos); metades Belebele
(split por link) como teto in-domain. Sem lote selado, sem push, sem download.

Gate (mata se qualquer metrica fora, nos dois sentidos cross-dataset):
precisao>=95% E deteccao>=95% E falsos_aceites<=5% dos ausentes.
Ressalva: Quati e rerank de pool julgado com muitos relevantes/query; remover
todos encolhe o pool (artefato anotado nos resultados), Belebele remove 1/488.
"""

import argparse
import collections
import hashlib
import json
import re
from pathlib import Path
import numpy as np
from absent_real import abstention, tune_tau, PT
from absent_signal import logreg, auc, norm_toks

FEATURES = [
    "top1_agree",
    "jac3",
    "jac5",
    "jac10",
    "rbo90_20",
    "rr_bm25_of_e5top1",
    "rr_e5_of_bm25top1",
    "cross_rr_min",
    "mean_rr_e5top5_in_bm25",
    "mean_rr_bm25top5_in_e5",
    "rrf_s1",
    "rrf_margin",
    "rrf_margin_rel",
    "rrf_entropy10",
    "rrf_top1_eq_e5",
    "rrf_top1_eq_bm25",
    "rrf_stability",
    "rr_rrf_top1_in_bm25",
    "rr_rrf_top1_in_e5",
    "qlen",
    "q_has_num",
]


def rrf_scores(bm25, e5, w=0.8, k=60):
    s = collections.defaultdict(float)
    for rank, d in enumerate(bm25, 1):
        s[d] += (1 - w) / (k + rank)
    for rank, d in enumerate(e5, 1):
        s[d] += w / (k + rank)
    return sorted(s.items(), key=lambda x: (-x[1], x[0]))


def _rr(ranking, doc):
    try:
        return 1.0 / (ranking.index(doc) + 1)
    except ValueError:
        return 0.0


def _jac(a, b, k):
    sa, sb = set(a[:k]), set(b[:k])
    return len(sa & sb) / max(1, len(sa | sb))


def _rbo(a, b, p=0.9, depth=20):
    seen_a, seen_b, total, weight = set(), set(), 0.0, 1.0
    for d in range(depth):
        if d < len(a):
            seen_a.add(a[d])
        if d < len(b):
            seen_b.add(b[d])
        total += weight * len(seen_a & seen_b) / (d + 1)
        weight *= p
    return (1 - p) * total


def rank_features(bm25, e5, query=""):
    fused = rrf_scores(bm25, e5)
    top1, s1 = fused[0]
    s2 = fused[1][1] if len(fused) > 1 else 0.0
    top10 = np.array([s for _, s in fused[:10]])
    p = top10 / top10.sum()
    tops = [rrf_scores(bm25, e5, w=w)[0][0] for w in (0.5, 0.65, 0.8, 0.9, 1.0)]
    stability = max(collections.Counter(tops).values()) / len(tops)
    qtoks = re.findall(r"[^\W_]+", query.lower(), flags=re.UNICODE)
    return [
        float(bm25[0] == e5[0]),
        _jac(bm25, e5, 3),
        _jac(bm25, e5, 5),
        _jac(bm25, e5, 10),
        _rbo(bm25, e5),
        _rr(bm25, e5[0]),
        _rr(e5, bm25[0]),
        min(_rr(bm25, e5[0]), _rr(e5, bm25[0])),
        float(np.mean([_rr(bm25, d) for d in e5[:5]])),
        float(np.mean([_rr(e5, d) for d in bm25[:5]])),
        s1,
        s1 - s2,
        (s1 - s2) / s1 if s1 else 0.0,
        float(-(p * np.log(p + 1e-12)).sum()),
        float(top1 == e5[0]),
        float(top1 == bm25[0]),
        stability,
        _rr(bm25, top1),
        _rr(e5, top1),
        float(len(qtoks)),
        float(any(t.isdigit() for t in qtoks)),
    ]


def lexical_features(query, fused_top_docs, passages):
    """Evidencia documental: overlap pergunta x doc top1/top3 do RRF."""
    qset = {t for t in norm_toks(query) if len(t) > 2 and t not in PT}
    nums = {t for t in norm_toks(query) if t.isdigit()}
    out = []
    for docs in (fused_top_docs[:1], fused_top_docs[:3]):
        best = [0.0, 0.0, 0.0]
        for d in docs:
            dset = set(norm_toks(passages.get(d, "")))
            vals = [
                len(qset & dset) / max(1, len(qset)),
                len({t[:4] for t in qset} & {t[:4] for t in dset}) / max(1, len(qset)),
                float(len(nums & dset)),
            ]
            best = [max(b, v) for b, v in zip(best, vals)]
        out += best
    return out  # [overlap1, cognato1, nums1, overlap3, cognato3, nums3]


def build(rows, queries, passages=None):
    """Pares presente/ausente; devolve X rank, X lexical (ou None), y, meta."""
    X, XL, y, identical, pool_absent, excluded = [], [], [], 0, [], 0
    for r in rows:
        if r["absent"] or not r["relevant"]:
            continue
        rel = set(r["relevant"])
        if len([d for d in r["bm25"] if d not in rel]) < 3:
            excluded += 1  # pool quase todo relevante: absent vazio, par fora
            continue
        for absent in (False, True):
            bm = [d for d in r["bm25"] if not absent or d not in rel]
            e5 = [d for d in r["e5"] if not absent or d not in rel]
            if absent:
                pool_absent.append(len(set(bm) | set(e5)))
                if bm == r["bm25"] and e5 == r["e5"]:
                    identical += 1
            X.append(rank_features(bm, e5, queries.get(r["qid"], "")))
            if passages is not None:
                top = [d for d, _ in rrf_scores(bm, e5)[:3]]
                XL.append(lexical_features(queries.get(r["qid"], ""), top, passages))
            y.append(int(absent))
    return (
        np.array(X),
        np.array(XL) if passages is not None else None,
        np.array(y),
        identical,
        pool_absent,
        excluded,
    )


def percentile_norm(X):
    """Calibracao idioma/categoria: percentil de cada feature no conjunto
    (distribuicao de referencia sem rotulos; implantavel offline)."""
    order = np.argsort(np.argsort(X, axis=0), axis=0)
    return order / max(1, len(X) - 1)


def metrics_at(conf, y, tau):
    m = abstention([(float(c), bool(a)) for c, a in zip(conf, y)], tau)
    m["false_accept_rate"] = 1 - (m["detection"] or 0)
    m["false_accepts"] = int(round(m["false_accept_rate"] * m["n_absent"]))
    return m


def oracle(conf, y):
    pairs = [(float(c), bool(a)) for c, a in zip(conf, y)]
    cand = [abstention(pairs, t) for t in sorted({c for c, _ in pairs})]
    hi_det = [c for c in cand if (c["detection"] or 0) >= 0.95 and c["precision"] is not None]
    hi_prec = [c for c in cand if (c["precision"] or 0) >= 0.95]
    return {
        "max_precision_at_detection95": max((c["precision"] for c in hi_det), default=None),
        "max_detection_at_precision95": max((c["detection"] for c in hi_prec), default=0.0),
        "auc_present": auc(conf, y),
    }


def evaluate(Xtr, ytr, Xte, yte):
    p_te, p_tr = logreg(Xtr, ytr, Xte)  # P(absent)
    conf_tr, conf_te = 1 - p_tr, 1 - p_te  # conf = P(presente); abstem se < tau
    tau = tune_tau([(float(c), bool(a)) for c, a in zip(conf_tr, ytr)])
    out = metrics_at(conf_te, yte, tau)
    out["oracle_validation"] = oracle(conf_te, yte)
    out["gate_pass"] = bool(
        (out["precision"] or 0) >= 0.95
        and (out["detection"] or 0) >= 0.95
        and out["false_accept_rate"] <= 0.05
    )
    return out


def fail_closed(Xtr, ytr, Xte, yte):
    """Regra fail-closed: aceita so com top1_agree E jac10>=t E stability=1;
    t ajustado no treino (max deteccao com precisao>=.95; senao Youden)."""
    i_agree, i_jac, i_stab = 0, FEATURES.index("jac10"), FEATURES.index("rrf_stability")

    def conf(X, t):
        ok = (X[:, i_agree] > 0.5) & (X[:, i_jac] >= t) & (X[:, i_stab] >= 0.999)
        return ok.astype(float)  # 1=aceita presente, 0=abstem

    best = None
    for t in [i / 20 for i in range(21)]:
        m = metrics_at(conf(Xtr, t), ytr, 0.5)
        key = (
            (1, m["detection"])
            if (m["precision"] or 0) >= 0.95
            else (0, (m["detection"] or 0) + m["present_kept"])
        )
        if best is None or key > best[0]:
            best = (key, t)
    out = metrics_at(conf(Xte, best[1]), yte, 0.5)
    out["jac10_threshold_tuned"] = best[1]
    out["gate_pass"] = bool(
        (out["precision"] or 0) >= 0.95
        and (out["detection"] or 0) >= 0.95
        and out["false_accept_rate"] <= 0.05
    )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", default=str(Path.home() / "workspace/aurix-e5-night"))
    ap.add_argument("--out", default="resultados-absent-concordancia.json")
    a = ap.parse_args()
    night = Path(a.night)
    qrows = [json.loads(ln) for ln in open(night / "quati.jsonl")]
    brows = [json.loads(ln) for ln in open(night / "belebele.jsonl")]
    topics = {}
    for line in open(night / "data/topics/quati_all_topics.tsv"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 2 and p[0].isdigit():
            topics[f"quati-{p[0]}"] = p[1]
    por = [json.loads(ln) for ln in open(night / "data/data/por_Latn.jsonl")]
    eng = [json.loads(ln) for ln in open(night / "data/data/eng_Latn.jsonl")]
    passages = {r["link"]: r["flores_passage"] for r in eng}
    bqueries = {f"belebele-{i}": r["question"] for i, r in enumerate(por)}
    half = np.array(
        [
            int(hashlib.sha256(por[i // 2]["link"].encode()).hexdigest(), 16) % 2
            for i in range(2 * len(brows))
        ]
    )

    Xq, _, yq, idq, poolq, exq = build(qrows, topics)
    Xb, XLb, yb, idb, poolb, exb = build(brows, bqueries, passages)
    result = {
        "status": "DEV_SEM_LOTE_SELADO",
        "slice": "seletor abstencao calibrado por risco, independente do score E5 (GPT 27/12/2026)",
        "features_rank": FEATURES,
        "gate": "precisao>=95% E deteccao>=95% E falsos_aceites<=5% nos DOIS sentidos cross-dataset; qualquer metrica fora mata",
        "construction": "absent=relevante(s) removido(s) dos rankings BM25/E5; pares 1:1; ajuste num conjunto, validacao no outro",
        "n": {"quati_pairs": int(len(yq)), "belebele_pairs": int(len(yb))},
        "identical_features_absent": {
            "quati": idq,
            "belebele": idb,
            "note": "relevante fora dos dois rankings: absent identico ao presente, teto irredutivel",
        },
        "quati_absent_pool_median": float(np.median(poolq)),
        "excluded_pool_lt3_remaining": {"quati": exq, "belebele": exb},
        "caveat_quati": "pool julgado com muitos relevantes/query; remover todos encolhe o pool e infla concordancia",
    }
    variants = {
        "rank_raw": (Xq, Xb),
        "rank_percentile_calibrado": (percentile_norm(Xq), percentile_norm(Xb)),
    }
    for name, (xq, xb) in variants.items():
        result[name] = {
            "tune_quati_validate_belebele": evaluate(xq, yq, xb, yb),
            "tune_belebele_validate_quati": evaluate(xb, yb, xq, yq),
        }
        result[name]["gate_pass"] = all(
            result[name][k]["gate_pass"] for k in result[name] if k.startswith("tune_")
        )
    result["fail_closed_rank"] = {
        "tune_quati_validate_belebele": fail_closed(Xq, yq, Xb, yb),
        "tune_belebele_validate_quati": fail_closed(Xb, yb, Xq, yq),
    }
    result["fail_closed_rank"]["gate_pass"] = all(
        result["fail_closed_rank"][k]["gate_pass"]
        for k in result["fail_closed_rank"]
        if k.startswith("tune_")
    )
    # Teto in-domain Belebele (split por link, dois sentidos), com/sem evidencia lexical
    for name, X in [("belebele_halves_rank", Xb), ("belebele_halves_rank_lexical", np.c_[Xb, XLb])]:
        result[name] = {
            f"tune{th}": evaluate(X[half == th], yb[half == th], X[half != th], yb[half != th])
            for th in (0, 1)
        }
    # AUC univariada por feature (presente alto), analise de erro
    result["feature_auc_present"] = {
        ds: {FEATURES[j]: round(auc(X[:, j], y), 4) for j in range(len(FEATURES))}
        for ds, X, y in [("quati", Xq, yq), ("belebele", Xb, yb)]
    }
    passed = any(
        result[k].get("gate_pass")
        for k in ("rank_raw", "rank_percentile_calibrado", "fail_closed_rank")
    )
    result["verdict"] = "PASS_ABSENT" if passed else "FAIL_ABSENT"
    if not passed:
        result["next"] = (
            "abandonar hipotese 'sinais internos bastam'; investigar "
            "evidencia negativa/cobertura do corpus, nao outro cross-encoder"
        )
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
