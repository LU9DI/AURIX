import json
import re
import math
import collections
from pathlib import Path
import numpy as np
from huggingface_hub import hf_hub_download
import onnxruntime as ort
from tokenizers import Tokenizer

OUT = Path(__file__).parent
model = hf_hub_download(
    "intfloat/multilingual-e5-small", "onnx/model_O4.onnx", local_dir=OUT / "model"
)
tokf = hf_hub_download(
    "intfloat/multilingual-e5-small", "onnx/tokenizer.json", local_dir=OUT / "model"
)
tok = Tokenizer.from_file(tokf)
sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
print("inputs", [i.name for i in sess.get_inputs()])


def embed(texts, prefix):
    vecs = []
    for i in range(0, len(texts), 32):
        batch = [prefix + t for t in texts[i : i + 32]]
        encs = tok.encode_batch(batch)
        mx = min(512, max(len(e.ids) for e in encs))
        ids = np.zeros((len(encs), mx), dtype=np.int64)
        mask = np.zeros_like(ids)
        tt = np.zeros_like(ids)
        for j, e in enumerate(encs):
            ids[j, : min(len(e.ids), 512)] = e.ids[:512]
            mask[j, : min(len(e.ids), 512)] = e.attention_mask[:512]
        feeds = {"input_ids": ids, "attention_mask": mask}
        names = {x.name for x in sess.get_inputs()}
        if "token_type_ids" in names:
            feeds["token_type_ids"] = tt
        h = sess.run(None, feeds)[0]
        m = mask[:, :, None].astype(np.float32)
        v = (h * m).sum(1) / np.clip(m.sum(1), 1, None)
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        vecs.append(v.astype(np.float32))
        print(prefix, i + len(batch), "/", len(texts), flush=True)
    return np.vstack(vecs)


def tokens(s):
    return re.findall(r"[^\W_]+", s.lower(), flags=re.UNICODE)


def bm25_rank(query, docs, top=100):
    # docs list (id,text); precomputed externally via closure alternative: simple per query over pool/corpus
    dt = [tokens(t) for _, t in docs]
    N = len(docs)
    avg = sum(map(len, dt)) / max(N, 1)
    df = collections.Counter()
    for d in dt:
        df.update(set(d))
    q = tokens(query)
    scores = []
    for (did, _), d in zip(docs, dt):
        tf = collections.Counter(d)
        s = 0.0
        for term in q:
            if term not in tf:
                continue
            idf = math.log(1 + (N - df[term] + 0.5) / (df[term] + 0.5))
            f = tf[term]
            s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(d) / avg))
        scores.append((s, did))
    return [d for s, d in sorted(scores, key=lambda x: (-x[0], x[1]))[:top]]


def bm25_corpus(queries, docs, top=100):
    dt = [tokens(t) for _, t in docs]
    N = len(docs)
    avg = sum(map(len, dt)) / N
    df = collections.Counter()
    for d in dt:
        df.update(set(d))
    idf = {t: math.log(1 + (N - c + 0.5) / (c + 0.5)) for t, c in df.items()}
    tfs = [collections.Counter(d) for d in dt]
    lens = [len(d) for d in dt]
    out = []
    for query in queries:
        scores = np.zeros(N)
        for term in tokens(query):
            if term not in idf:
                continue
            for i, tf in enumerate(tfs):
                f = tf.get(term, 0)
                if f:
                    scores[i] += idf[term] * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * lens[i] / avg))
        idx = np.argsort(-scores)[:top]
        out.append([docs[i][0] for i in idx])
    return out


def write_jsonl(name, rows):
    with open(OUT / name, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(name, len(rows))


# Belebele PT question -> EN passages
por = [
    json.loads(line)
    for line in open(
        hf_hub_download(
            "facebook/belebele", "data/por_Latn.jsonl", repo_type="dataset", local_dir=OUT / "data"
        )
    )
]
eng = [
    json.loads(line)
    for line in open(
        hf_hub_download(
            "facebook/belebele", "data/eng_Latn.jsonl", repo_type="dataset", local_dir=OUT / "data"
        )
    )
]
passages = {}
for r in eng:
    passages[f"{r['link']}|{r['ds']}"] = r["flores_passage"]
docs = list(passages.items())
qv = embed([r["question"] for r in por], "query: ")
dv = embed([t for _, t in docs], "passage: ")
sims = qv @ dv.T
e5 = [[docs[i][0] for i in np.argsort(-sims[j])[:100]] for j in range(len(por))]
bm = bm25_corpus([r["question"] for r in por], docs)
rows = [
    {
        "qid": f"belebele-{i}",
        "relevant": [f"{r['link']}|{r['ds']}"],
        "bm25": bm[i],
        "e5": e5[i],
        "absent": False,
    }
    for i, r in enumerate(por)
]
write_jsonl("belebele.jsonl", rows)
# Quati judged pool
topics = {}
for line in open(
    hf_hub_download(
        "unicamp-dl/quati",
        "topics/quati_all_topics.tsv",
        repo_type="dataset",
        local_dir=OUT / "data",
    )
):
    p = line.rstrip("\n").split("\t")
    if len(p) >= 2 and p[0].isdigit():
        topics[int(p[0])] = p[1]
qrels = collections.defaultdict(dict)
for line in open(
    hf_hub_download(
        "unicamp-dl/quati", "qrels/quati_1M_qrels.txt", repo_type="dataset", local_dir=OUT / "data"
    )
):
    p = line.split()
    if len(p) >= 4:
        qrels[int(p[0])][p[2]] = int(p[3])
need = {pid for d in qrels.values() for pid in d}
print("quati queries", len(qrels), "judged", len(need))
tsv = hf_hub_download(
    "unicamp-dl/quati", "quati_1M.tsv", repo_type="dataset", local_dir=OUT / "data"
)
texts = {}
with open(tsv, errors="ignore") as f:
    for line in f:
        pid, sep, txt = line.rstrip("\n").partition("\t")
        if pid in need:
            texts[pid] = txt
        if len(texts) == len(need):
            break
print("texts found", len(texts))
rows = []
for qid in sorted(qrels):
    pool = [(pid, texts[pid]) for pid in qrels[qid] if pid in texts]
    rel = [pid for pid, s in qrels[qid].items() if s > 0 and pid in texts]
    if not pool or qid not in topics:
        continue
    qv1 = embed([topics[qid]], "query: ")
    dv1 = embed([t for _, t in pool], "passage: ")
    order = np.argsort(-(qv1 @ dv1.T)[0])
    rows.append(
        {
            "qid": f"quati-{qid}",
            "relevant": rel,
            "bm25": bm25_rank(topics[qid], pool),
            "e5": [pool[i][0] for i in order[:100]],
            "absent": not rel,
        }
    )
write_jsonl("quati.jsonl", rows)
for name, cut in [("quati.jsonl", 3), ("belebele.jsonl", 10)]:
    rs = [json.loads(line) for line in open(OUT / name)]
    pres = [r for r in rs if not r["absent"]]
    for m in ["bm25", "e5"]:
        hits = sum(bool(set(r[m][:cut]) & set(r["relevant"])) for r in pres)
        print(name, m, f"hit@{cut}", hits, "/", len(pres))
