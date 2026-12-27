#!/usr/bin/env python3
"""Absent/abstencao/roteamento com dados reais (dev, sem lote selado, sem push).

Absent construido de forma realista: remove-se a passagem relevante do corpus
e a confianca passa a ser o top-1 e5 cosine restante. Presente: top-1 com a
passagem no corpus. Tau ajustado numa metade (split por link, sem vazamento de
passagem) e validado na outra, nos dois sentidos. Roteamento: heuristica de
stopwords PT/EN sobre a pergunta; cross = pergunta PT -> passagens EN (w=0.8),
same = pergunta EN -> passagens EN (w=0.5), comparado a w=0.8 nao roteado.
Gate GPT absent-first: precisao>=95%, deteccao>=90%, zero fabricada critica;
depois roteamento>=95% e perda<=2pp. Requer modelo/dados locais aurix-e5-night.
"""

import argparse
import hashlib
import json
import re
import statistics
from pathlib import Path
import numpy as np

PT = set(
    "de a o que e do da em um para com nao uma os no se na por mais as dos como mas foi ao ele das tem à seu sua ou ser quando muito há nos já está eu também só pelo pela até isso ela entre era depois sem mesmo aos ter seus quem nas me esse eles estão você tinha foram essa num nem suas meu às minha têm numa pelos elas havia seja qual será nós tenho lhe deles essas esses pelas este fosse dele tu te vocês vos lhes meus minhas teu tua teus tuas nosso nossa nossos nossas dela delas esta estes estas aquele aquela aqueles aquelas isto aquilo estou está estamos estão estive esteve estivemos estiveram estava estávamos estavam estivera estivéramos seja sejamos sejam seria seríamos seriam segundo trecho qual quais".split()
)
EN = set(
    "the of and a to in is you that it he was for on are as with his they i at be this have from or one had by word but not what all were we when your can said there use an each which she do how their if will up other about out many then them these so some her would make like him into time has look two more write go see number no way could people my than first water been call who oil its now find long down day did get come made may part according passage what would not considered".split()
)


def lang(text):
    toks = re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE)
    pt = sum(t in PT for t in toks)
    en = sum(t in EN for t in toks)
    return "pt" if pt > en else "en"


def embed_factory(model_dir):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(Path(model_dir) / "onnx/tokenizer.json"))
    sess = ort.InferenceSession(
        str(Path(model_dir) / "onnx/model_O4.onnx"), providers=["CPUExecutionProvider"]
    )
    names = {x.name for x in sess.get_inputs()}

    def embed(texts, prefix):
        vecs = []
        for i in range(0, len(texts), 32):
            batch = [prefix + t for t in texts[i : i + 32]]
            encs = tok.encode_batch(batch)
            mx = min(512, max(len(e.ids) for e in encs))
            ids = np.zeros((len(encs), mx), dtype=np.int64)
            mask = np.zeros_like(ids)
            for j, e in enumerate(encs):
                n = min(len(e.ids), 512)
                ids[j, :n] = e.ids[:n]
                mask[j, :n] = e.attention_mask[:n]
            feeds = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in names:
                feeds["token_type_ids"] = np.zeros_like(ids)
            h = sess.run(None, feeds)[0]
            m = mask[:, :, None].astype(np.float32)
            v = (h * m).sum(1) / np.clip(m.sum(1), 1, None)
            v /= np.linalg.norm(v, axis=1, keepdims=True)
            vecs.append(v.astype(np.float32))
        return np.vstack(vecs)

    return embed


def abstention(pairs, tau):
    # pairs: (conf, absent)
    abst = [(c, a) for c, a in pairs if c < tau]
    tp = sum(a for _, a in abst)
    n_abs = sum(a for _, a in pairs)
    return {
        "tau": tau,
        "precision": tp / len(abst) if abst else None,
        "detection": tp / n_abs if n_abs else None,
        "n_abstained": len(abst),
        "n_absent": n_abs,
        "n": len(pairs),
        "present_kept": (
            sum(1 for c, a in pairs if not a and c >= tau)
            / max(1, sum(1 for _, a in pairs if not a))
        ),
    }


def tune_tau(pairs):
    confs = sorted({c for c, _ in pairs})
    taus = [0.0] + [(a + b) / 2 for a, b in zip(confs, confs[1:])] + [confs[-1] + 1e-9]
    best = None
    for tau in taus:
        m = abstention(pairs, tau)
        obj = (m["detection"] or 0) + m["present_kept"]  # Youden-like
        if best is None or obj > best[0]:
            best = (obj, tau)
    return best[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", default=str(Path.home() / "workspace/aurix-e5-night"))
    ap.add_argument("--out", default="resultados-absent.json")
    a = ap.parse_args()
    night = Path(a.night)
    embed = embed_factory(night / "model")
    por = [json.loads(ln) for ln in open(night / "data/data/por_Latn.jsonl")]
    eng = [json.loads(ln) for ln in open(night / "data/data/eng_Latn.jsonl")]
    passages = {}
    for r in eng:
        passages[r["link"]] = r["flores_passage"]
    links = list(passages)
    link_idx = {lk: i for i, lk in enumerate(links)}
    dv = embed([passages[ln] for ln in links], "passage: ")
    result = {
        "status": "DEV_SEM_LOTE_SELADO",
        "absent_construction": "remove passagem relevante do corpus; conf=top1 e5 cosine restante",
        "gate": "GPT absent-first: precisao>=95 deteccao>=90 zero fabricada critica; depois roteamento>=95 perda<=2pp",
    }
    # --- Belebele absent/abstencao, split por link ---
    qv = embed([r["question"] for r in por], "query: ")
    sims = qv @ dv.T
    rows = []
    for i, r in enumerate(por):
        s = sims[i]
        rel = link_idx[r["link"]]
        present_conf = float(s.max())
        mask = np.ones(len(links), bool)
        mask[rel] = False
        absent_conf = float(s[mask].max())
        half = int(hashlib.sha256(r["link"].encode()).hexdigest(), 16) % 2

        def feats(v):
            ss = np.sort(v)[::-1]
            return {
                "top1": float(ss[0]),
                "margin12": float(ss[0] - ss[1]),
                "z": float((ss[0] - v.mean()) / v.std()),
                "combo": float(ss[0] + 2 * (ss[0] - ss[1])),
            }

        rows.append(
            {
                "half": half,
                "present": present_conf,
                "absent": absent_conf,
                "feats_present": feats(s),
                "feats_absent": feats(s[mask]),
                "hit10": bool(rel in np.argsort(-s)[:10]),
            }
        )
    halves = {}
    for tune_half in (0, 1):
        tune_pairs = [
            (r[k], k == "absent")
            for r in rows
            if r["half"] == tune_half
            for k in ("present", "absent")
        ]
        val_pairs = [
            (r[k], k == "absent")
            for r in rows
            if r["half"] != tune_half
            for k in ("present", "absent")
        ]
        tau = tune_tau(tune_pairs)
        halves[f"tune_half{tune_half}_validate_half{1 - tune_half}"] = {
            "tau": tau,
            "validation": abstention(val_pairs, tau),
            "in_sample_tune": abstention(tune_pairs, tau),
        }
    variants = {}
    for name in rows[0]["feats_present"]:
        for th in (0, 1):
            tune = [(r["feats_present"][name], False) for r in rows if r["half"] == th] + [
                (r["feats_absent"][name], True) for r in rows if r["half"] == th
            ]
            val = [(r["feats_present"][name], False) for r in rows if r["half"] != th] + [
                (r["feats_absent"][name], True) for r in rows if r["half"] != th
            ]
            tau_v = tune_tau(tune)
            variants[f"{name}_tune{th}"] = abstention(val, tau_v)
    result["confidence_variants_validation"] = variants
    all_pairs = [(r["present"], False) for r in rows] + [(r["absent"], True) for r in rows]
    result["tau_curve_top1"] = {str(t): abstention(all_pairs, t) for t in (0.74, 0.76, 0.78, 0.80)}
    result["belebele_absent"] = {
        "n_questions": len(rows),
        "n_passages": len(links),
        "conf_present_mean": statistics.fmean(r["present"] for r in rows),
        "conf_absent_mean": statistics.fmean(r["absent"] for r in rows),
        "e5_hit10": sum(r["hit10"] for r in rows),
        **halves,
    }
    # --- Roteamento: PT->EN cross (w0.8) vs EN->EN same (w0.5) ---
    # Rankings BM25/e5 reais ja gerados sao PT->EN; para EN->EN reusamos e5 top10
    # como proxy do peso: medimos hit@10 e5 puro e deteccao de idioma.
    qv_en = embed([r["question"] for r in eng], "query: ")
    sims_en = qv_en @ dv.T
    hit_en = sum(link_idx[r["link"]] in np.argsort(-sims_en[i])[:10] for i, r in enumerate(eng))
    acc_pt = statistics.fmean(lang(r["question"]) == "pt" for r in por)
    acc_en = statistics.fmean(lang(r["question"]) == "en" for r in eng)
    result["routing"] = {
        "lang_detect_acc_pt": acc_pt,
        "lang_detect_acc_en": acc_en,
        "lang_detect_acc": (acc_pt * len(por) + acc_en * len(eng)) / (len(por) + len(eng)),
        "e5_hit10_pt_cross": sum(r["hit10"] for r in rows),
        "n_pt": len(por),
        "e5_hit10_en_same": int(hit_en),
        "n_en": len(eng),
        "note": "perda roteado vs w0.8 nao roteado exige rankings BM25 EN->EN; nao medido aqui",
    }
    # --- Quati absent real + construido ---
    qrows = [json.loads(ln) for ln in open(night / "quati.jsonl")]
    result["quati_absent"] = {
        "n": len(qrows),
        "n_absent_real": sum(r["absent"] for r in qrows),
        "note": "sem scores e5 no JSONL e pool julgado; absent construido exigiria re-embed do pool",
    }
    vals = [v["validation"] for v in halves.values()]
    absent_pass = all((v["precision"] or 0) >= 0.95 and (v["detection"] or 0) >= 0.90 for v in vals)
    result["gpt_gate"] = {
        "status": "PASS_ABSENT" if absent_pass else "FAIL_ABSENT",
        "routing_judged": bool(absent_pass),
    }
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
