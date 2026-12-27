#!/usr/bin/env python3
"""Auditoria de cobertura documental / evidencia negativa explicita (dev).

Slice GPT 27/12/2026 apos FAIL_ABSENT de score E5, cross-encoder e seletor
por concordancia (oraculo P@D95 ~51-53% cross): sinal de COBERTURA,
independente de scores/concordancia de ranking. Facetas da query (termos de
conteudo, entidades capitalizadas, numeros/datas, termos raros por DF) sao
auditadas contra (a) textos dos top-k recuperados e (b) o corpus inteiro
(DF por faceta, faceta com DF=0 = evidencia negativa explicita, melhor
cobertura num unico documento, co-ocorrencia de todas as facetas).
Ranking so seleciona quais documentos sao top-k; nenhuma feature usa
score, rank, margem ou concordancia.

Absent construido como nas rodadas anteriores: relevante(s) removido(s)
dos rankings E do corpus auditado (DF/co-ocorrencia recalculados sem eles).
Quati: textos do pool + varredura unica do quati_1M.tsv (1,1 GB) p/ DF e
co-ocorrencia das facetas. Belebele: query PT x corpus EN (488 passagens);
match por prefixo de 4 letras (cognatos) ou exato, igual nos dois conjuntos.
Ajuste num conjunto, validacao no outro (dois sentidos) + metades Belebele.
Sem lote selado, sem download, sem push.

Gate (inalterado): precisao>=95% E deteccao>=95% E falsos_aceites<=5% nos
DOIS sentidos cross-dataset. Oraculo P@D95 <95% mata a linha absent com
estes sinais.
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
from absent_real import PT, EN
from absent_signal import auc, norm_toks
from absent_concordancia import rrf_scores, evaluate

STOP = PT | EN
FEATURES = [
    "cov_union_top3",
    "cov_union_top10",
    "cov_maxdoc_top10",
    "cov_idf_top10",
    "all_facets_one_doc_top10",
    "missing_mandatory_top10",
    "entity_cov_top10",
    "number_cov_top10",
    "rare_cov_top10",
    "neg_evidence_top10",
    "corpus_frac_df0",
    "corpus_min_logdf",
    "corpus_mean_logdf",
    "corpus_best_doc_cov",
    "corpus_all_facets_one_doc",
    "corpus_missing_mandatory_frac",
    "n_facets",
    "has_entity",
    "has_number",
]
NEG = {"nao", "nunca", "nenhum", "nenhuma", "jamais", "not", "no", "never", "none", "without"}


def facet_key(tok):
    """Chave de match: prefixo4 p/ termos longos (morfologia/cognato)."""
    return tok[:4] if len(tok) >= 5 and tok.isalpha() else tok


def facets(query):
    """Facetas: conteudo (len>3, nao-stop), entidades, numeros. Dedup por chave."""
    toks = norm_toks(query)
    content = [t for t in toks if len(t) > 3 and t not in STOP]
    numbers = [t for t in toks if t.isdigit()]
    words = re.findall(r"[^\W_]+", query, flags=re.UNICODE)
    entities = []
    for i, w in enumerate(words):
        if i > 0 and w[:1].isupper() and len(w) > 2:
            entities += norm_toks(w)
    out, seen = [], set()
    for kind, group in (("entity", entities), ("number", numbers), ("content", content)):
        for t in group:
            k = facet_key(t)
            if k not in seen:
                seen.add(k)
                out.append({"tok": t, "key": k, "kind": kind})
    return out


def doc_keys(text):
    return {facet_key(t) for t in norm_toks(text)}


def coverage_features(facs, top_texts, corpus):
    """corpus: dict key->df, best_doc_cov, all_one_doc (ja sem relevantes
    se absent). top_texts: textos top10 em ordem."""
    if not facs:
        facs = [{"tok": "", "key": "\0", "kind": "content"}]
    keys = [f["key"] for f in facs]
    keyset = set(keys)
    dsets = [doc_keys(t) for t in top_texts]

    def union(ds):
        return len(keyset & set().union(*ds)) / len(keys) if ds else 0.0

    maxdoc = max((len(keyset & d) / len(keys) for d in dsets), default=0.0)
    df = corpus["df"]
    idf = {k: math.log(1 + corpus["n_docs"] / (1 + df.get(k, 0))) for k in keys}
    top10_union = set().union(*dsets[:10]) if dsets else set()
    cov_idf = sum(idf[k] for k in keys if k in top10_union) / max(1e-9, sum(idf.values()))
    mand = [f for f in facs if f["kind"] in ("entity", "number")]
    ent = [f for f in facs if f["kind"] == "entity"]
    num = [f for f in facs if f["kind"] == "number"]
    med_df = float(np.median([df.get(k, 0) for k in keys]))
    rare = [f for f in facs if df.get(f["key"], 0) <= med_df]

    def frac(group, s):
        return sum(f["key"] in s for f in group) / len(group) if group else 0.0

    neg = 0.0
    if dsets:
        neg = np.mean([bool(d & NEG) and bool(d & keyset) for d in dsets[:10]])
    return [
        union(dsets[:3]),
        union(dsets[:10]),
        maxdoc,
        cov_idf,
        float(maxdoc >= 0.999),
        1 - frac(mand, top10_union) if mand else 0.0,
        frac(ent, top10_union),
        frac(num, top10_union),
        frac(rare, top10_union),
        float(neg),
        float(np.mean([df.get(k, 0) == 0 for k in keys])),
        float(min(math.log1p(df.get(k, 0)) for k in keys)),
        float(np.mean([math.log1p(df.get(k, 0)) for k in keys])),
        corpus["best_doc_cov"],
        float(corpus["all_one_doc"]),
        1 - frac(mand, {k for k in keys if df.get(k, 0) > 0}) if mand else 0.0,
        float(len(facs)),
        float(bool(ent)),
        float(bool(num)),
    ]


def corpus_stats_belebele(facs_by_qid, passages, relevant_by_qid):
    """DF/co-ocorrencia exatos sobre as 488 passagens, presente e absent."""
    dsets = {d: doc_keys(t) for d, t in passages.items()}
    out = {}
    for qid, facs in facs_by_qid.items():
        keys = {f["key"] for f in facs}
        for absent in (False, True):
            rel = relevant_by_qid[qid] if absent else set()
            df = collections.Counter()
            best = 0.0
            for d, ds in dsets.items():
                if d in rel:
                    continue
                hit = keys & ds
                df.update(hit)
                best = max(best, len(hit) / max(1, len(keys)))
            out[(qid, absent)] = {
                "df": dict(df),
                "n_docs": len(dsets) - len(rel),
                "best_doc_cov": best,
                "all_one_doc": best >= 0.999,
            }
    return out


_ACCENT = {}
for _c in "àáâãäèéêëìíîïòóôõöùúûüçñ":
    _ACCENT[ord(_c)] = unicodedata.normalize("NFKD", _c)[0]
_TRANS = str.maketrans(_ACCENT)


def scan_quati_corpus(path, facs_by_qid, relevant_by_qid, pool_ids):
    """Varredura unica do quati_1M.tsv: textos do pool, DF das chaves de
    faceta e melhor cobertura num documento, presente e absent (sem os
    relevantes de cada query)."""
    key_to_q = collections.defaultdict(list)
    for qid, facs in facs_by_qid.items():
        for f in facs:
            key_to_q[f["key"]].append(qid)
    keys = sorted(key_to_q, key=len, reverse=True)
    pat = re.compile(r"\b(" + "|".join(map(re.escape, keys)) + r")")
    df_all, df_rel = collections.Counter(), collections.defaultdict(collections.Counter)
    best = {(q, a): 0.0 for q in facs_by_qid for a in (False, True)}
    nfac = {q: max(1, len(f)) for q, f in facs_by_qid.items()}
    rel_of = collections.defaultdict(set)
    for qid, rels in relevant_by_qid.items():
        for d in rels:
            rel_of[d].add(qid)
    texts, n_docs = {}, 0
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            n_docs += 1
            doc_id, _, text = line.partition("\t")
            if doc_id in pool_ids:
                texts[doc_id] = text
            low = text.lower().translate(_TRANS)
            matched = set(pat.findall(low))
            if not matched:
                continue
            df_all.update(matched)
            per_q = collections.defaultdict(set)
            for k in matched:
                for qid in key_to_q[k]:
                    per_q[qid].add(k)
            rel_qs = rel_of.get(doc_id, set())
            for qid, hit in per_q.items():
                cov = len(hit) / nfac[qid]
                if cov > best[(qid, False)]:
                    best[(qid, False)] = cov
                if qid in rel_qs:
                    df_rel[qid].update(hit)
                elif cov > best[(qid, True)]:
                    best[(qid, True)] = cov
    out = {}
    for qid, facs in facs_by_qid.items():
        for absent in (False, True):
            df = {
                f["key"]: df_all[f["key"]] - (df_rel[qid][f["key"]] if absent else 0) for f in facs
            }
            out[(qid, absent)] = {
                "df": df,
                "n_docs": n_docs - (len(relevant_by_qid[qid]) if absent else 0),
                "best_doc_cov": best[(qid, absent)],
                "all_one_doc": best[(qid, absent)] >= 0.999,
            }
    return out, texts, n_docs


def build(rows, queries, texts, corpus_by_qa):
    X, y, excluded = [], [], 0
    for r in rows:
        if r.get("absent") or not r["relevant"]:
            continue
        rel = set(r["relevant"])
        if len([d for d in r["bm25"] if d not in rel]) < 3:
            excluded += 1
            continue
        facs = facets(queries.get(r["qid"], ""))
        for absent in (False, True):
            bm = [d for d in r["bm25"] if not absent or d not in rel]
            e5 = [d for d in r["e5"] if not absent or d not in rel]
            top = [d for d, _ in rrf_scores(bm, e5)[:10]]
            X.append(
                coverage_features(
                    facs, [texts.get(d, "") for d in top], corpus_by_qa[(r["qid"], absent)]
                )
            )
            y.append(int(absent))
    return np.array(X), np.array(y), excluded


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", default=str(Path.home() / "workspace/aurix-e5-night"))
    ap.add_argument("--out", default="resultados-absent-cobertura.json")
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

    qfacs = {r["qid"]: facets(topics.get(r["qid"], "")) for r in qrows}
    qrel = {r["qid"]: set(r["relevant"]) for r in qrows}
    pool = set()
    for r in qrows:
        pool |= set(r["bm25"]) | set(r["e5"]) | set(r["relevant"])
    qcorpus, qtexts, n_quati_docs = scan_quati_corpus(
        night / "data/quati_1M.tsv", qfacs, qrel, pool
    )
    bfacs = {r["qid"]: facets(bqueries.get(r["qid"], "")) for r in brows}
    brel = {r["qid"]: set(r["relevant"]) for r in brows}
    bcorpus = corpus_stats_belebele(bfacs, passages, brel)

    Xq, yq, exq = build(qrows, topics, qtexts, qcorpus)
    Xb, yb, exb = build(brows, bqueries, passages, bcorpus)
    result = {
        "status": "DEV_SEM_LOTE_SELADO",
        "slice": "auditoria cobertura documental/evidencia negativa explicita, independente de ranking (GPT 27/12/2026)",
        "features": FEATURES,
        "gate": "precisao>=95% E deteccao>=95% E falsos_aceites<=5% nos DOIS sentidos cross-dataset; oraculo P@D95<95 mata",
        "construction": "absent=relevante(s) fora dos rankings E do corpus auditado (DF/co-ocorrencia sem eles); pares 1:1; match prefixo4/exato; Quati corpus 1M varrido, Belebele 488 passagens EN query PT",
        "n": {
            "quati_pairs": int(len(yq)),
            "belebele_pairs": int(len(yb)),
            "quati_corpus_docs": n_quati_docs,
            "quati_pool_texts_found": len(qtexts),
            "quati_pool_ids": len(pool),
        },
        "excluded_pool_lt3_remaining": {"quati": exq, "belebele": exb},
        "facet_stats": {
            ds: {
                "mean_facets": float(np.mean([len(f) for f in facs.values()])),
                "frac_queries_with_entity": float(
                    np.mean([any(x["kind"] == "entity" for x in f) for f in facs.values()])
                ),
                "frac_queries_with_number": float(
                    np.mean([any(x["kind"] == "number" for x in f) for f in facs.values()])
                ),
            }
            for ds, facs in (("quati", qfacs), ("belebele", bfacs))
        },
    }
    result["coverage_cross"] = {
        "tune_quati_validate_belebele": evaluate(Xq, yq, Xb, yb),
        "tune_belebele_validate_quati": evaluate(Xb, yb, Xq, yq),
    }
    result["coverage_cross"]["gate_pass"] = all(
        result["coverage_cross"][k]["gate_pass"]
        for k in result["coverage_cross"]
        if k.startswith("tune_")
    )
    result["belebele_halves_coverage"] = {
        f"tune{th}": evaluate(Xb[half == th], yb[half == th], Xb[half != th], yb[half != th])
        for th in (0, 1)
    }
    result["feature_auc_present"] = {
        ds: {FEATURES[j]: round(auc(X[:, j], y), 4) for j in range(len(FEATURES))}
        for ds, X, y in (("quati", Xq, yq), ("belebele", Xb, yb))
    }
    # Diagnostico: cobertura + sinais de concordancia (nao e o gate do slice)
    from absent_concordancia import build as build_rank

    Xrq, _, _, _, _, _ = build_rank(qrows, topics)
    Xrb, _, _, _, _, _ = build_rank(brows, bqueries)
    result["diagnostic_coverage_plus_rank"] = {
        "tune_quati_validate_belebele": evaluate(np.c_[Xq, Xrq], yq, np.c_[Xb, Xrb], yb),
        "tune_belebele_validate_quati": evaluate(np.c_[Xb, Xrb], yb, np.c_[Xq, Xrq], yq),
    }
    passed = result["coverage_cross"]["gate_pass"]
    result["verdict"] = "PASS_ABSENT" if passed else "FAIL_ABSENT"
    if not passed:
        result["next"] = (
            "matar linha absent com sinais internos/cobertura "
            "lexical; proximo fora de absent: congelar config de "
            "recuperacao (RRF w0,8) e medir em lote inedito, ou "
            "absent so com verificacao semantica/geracao com "
            "citacao obrigatoria (fora deste escopo)"
        )
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
