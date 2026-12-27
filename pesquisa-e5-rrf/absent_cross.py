#!/usr/bin/env python3
"""Cross-encoder leve CPU como verificador absent (dev, sem push/lote selado).

Espera modelo ONNX local de sequence-classification (ex.:
cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 exportado) em --model-dir com
tokenizer.json + model.onnx. Sem modelo: TRAVA_MODELO_AUSENTE, exit 2
(download exige aprovacao; nao baixa sozinho).
Score: logit (pergunta PT, passagem top1 e5 EN) presente vs ausente
(passagem relevante removida), top1 e max top5; combinado com e5 top1 via
logreg, split por link dois sentidos. Gate GPT: precisao>=95, deteccao>=95,
falsos aceites<=5%, ganho em lote inedito (validacao nunca vista no tune).
"""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
import numpy as np
from absent_real import embed_factory
from absent_signal import evaluate


def cross_factory(model_dir):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(Path(model_dir) / "tokenizer.json"))
    sess = ort.InferenceSession(
        str(Path(model_dir) / "model.onnx"), providers=["CPUExecutionProvider"]
    )
    names = {x.name for x in sess.get_inputs()}

    def score(pairs):
        out = []
        for i in range(0, len(pairs), 16):
            encs = [tok.encode(q, p) for q, p in pairs[i : i + 16]]
            mx = min(512, max(len(e.ids) for e in encs))
            ids = np.zeros((len(encs), mx), dtype=np.int64)
            mask = np.zeros_like(ids)
            tt = np.zeros_like(ids)
            for j, e in enumerate(encs):
                n = min(len(e.ids), 512)
                ids[j, :n] = e.ids[:n]
                mask[j, :n] = e.attention_mask[:n]
                if e.type_ids:
                    tt[j, :n] = e.type_ids[:n]
            feeds = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in names:
                feeds["token_type_ids"] = tt
            logits = sess.run(None, feeds)[0]
            out.extend(float(x[-1]) for x in np.atleast_2d(logits))
        return np.array(out)

    return score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", default=str(Path.home() / "workspace/aurix-e5-night"))
    ap.add_argument(
        "--model-dir", default=str(Path.home() / "workspace/aurix-e5-night/cross-encoder")
    )
    ap.add_argument("--out", default="resultados-absent-cross.json")
    a = ap.parse_args()
    night, md = Path(a.night), Path(a.model_dir)
    if not (md / "model.onnx").exists() or not (md / "tokenizer.json").exists():
        print(
            json.dumps(
                {
                    "status": "TRAVA_MODELO_AUSENTE",
                    "model_dir": str(md),
                    "esperado": "cross-encoder leve multilingue ONNX (mmarco-mMiniLMv2-L12-H384-v1) + tokenizer.json",
                    "gate": "precisao>=95 deteccao>=95 falsos_aceites<=5 lote inedito",
                }
            )
        )
        return 2
    t0 = time.time()
    embed = embed_factory(night / "model")
    cross = cross_factory(md)
    por = [json.loads(ln) for ln in open(night / "data/data/por_Latn.jsonl")]
    eng = [json.loads(ln) for ln in open(night / "data/data/eng_Latn.jsonl")]
    passages = {}
    for r in eng:
        passages[r["link"]] = r["flores_passage"]
    links = list(passages)
    lidx = {lk: i for i, lk in enumerate(links)}
    dv = embed([passages[ln] for ln in links], "passage: ")
    qv = embed([r["question"] for r in por], "query: ")
    sims = qv @ dv.T
    pairs, meta = [], []
    for i, r in enumerate(por):
        rel = lidx[r["link"]]
        h = int(hashlib.sha256(r["link"].encode()).hexdigest(), 16) % 2
        for absent in (False, True):
            order = np.argsort(
                -np.where(np.arange(len(links)) == rel, -9 if absent else sims[i], sims[i])
            )
            top5 = order[:5]
            for d in top5:
                pairs.append((r["question"], passages[links[d]]))
            meta.append((absent, h, float(sims[i][top5[0]])))
    scores = cross(pairs).reshape(len(meta), 5)
    X = np.c_[scores[:, 0], scores.max(1), scores.mean(1), [m[2] for m in meta]]
    y = np.array([int(m[0]) for m in meta])
    half = np.array([m[1] for m in meta])
    result = {
        "status": "DEV_SEM_LOTE_SELADO",
        "n": len(y),
        "gate": "GPT: precisao>=95 deteccao>=95 falsos_aceites<=5 lote inedito",
        "cpu_seconds": round(time.time() - t0, 1),
    }
    result.update(evaluate(X[:, :3], y, half, "cross_encoder"))
    result.update(evaluate(X, y, half, "cross_encoder_e5"))
    result["verdict"] = (
        "PASS_ABSENT"
        if any(v["gate_pass"] for v in result.values() if isinstance(v, dict) and "gate_pass" in v)
        else "FAIL_ABSENT"
    )
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
