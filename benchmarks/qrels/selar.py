#!/usr/bin/env python3
"""Qrels seladas — split dev/held-out, selo SHA-256, verificação.

Desenho executável: dev >=300 queries (tuning livre), held-out >=600
(selado: hash no manifesto, acesso só em avaliação pré-registrada).
Split determinístico por hash da query_id — mesma query nunca cai nos
dois lados, e re-rodar não muda a partição. Julgamentos graduados 0-3.
Gate de promoção (registrado, não aplicado aqui): delta nDCG@10 >=+0,010
com IC95 inferior >0 no held-out, RSS <=0,4 GiB, recall exato.
"""
import hashlib
import json
import sys
from collections import Counter

DEV_MIN, HELDOUT_MIN = 300, 600

def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode()

def sha256(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()

def split(queries, dev_frac=0.33):
    """Partição determinística e disjunta por hash(query_id)."""
    dev, held = [], []
    for q in queries:
        h = int(hashlib.sha256(q["query_id"].encode()).hexdigest()[:8], 16)
        (dev if h / 0xFFFFFFFF < dev_frac else held).append(q)
    return dev, held

def validate_qrels(queries):
    errs = []
    ids = [q["query_id"] for q in queries]
    if len(ids) != len(set(ids)):
        errs.append("query_id duplicado")
    for q in queries:
        for j in q.get("julgamentos", []):
            if j["grau"] not in (0, 1, 2, 3):
                errs.append(f"{q['query_id']}: grau fora de 0-3")
            if not j.get("anotadores"):
                errs.append(f"{q['query_id']}: julgamento sem anotador")
    return errs

def seal(queries):
    """Manifesto de selo do held-out; recusa selar abaixo do mínimo."""
    dev, held = split(queries)
    errs = validate_qrels(queries)
    if len(dev) < DEV_MIN:
        errs.append(f"dev {len(dev)} < {DEV_MIN}")
    if len(held) < HELDOUT_MIN:
        errs.append(f"held-out {len(held)} < {HELDOUT_MIN}")
    if errs:
        raise ValueError("; ".join(sorted(set(errs))))
    return {"dev_n": len(dev), "heldout_n": len(held),
            "dev_sha256": sha256(dev), "heldout_sha256": sha256(held),
            "graus": dict(Counter(j["grau"] for q in held
                                  for j in q["julgamentos"])),
            "regra": "held-out só em avaliação pré-registrada; sem tuning nele"}

def verify(queries, manifest):
    """Hash travado no manifesto, dev/held-out separados e disjuntos.

    Qualquer adulteração, troca de lado ou query nos dois lados quebra.
    """
    dev, held = split(queries)
    dev_ids = {q["query_id"] for q in dev}
    held_ids = {q["query_id"] for q in held}
    return (not dev_ids & held_ids
            and len(dev) == manifest["dev_n"]
            and len(held) == manifest["heldout_n"]
            and sha256(dev) == manifest["dev_sha256"]
            and sha256(held) == manifest["heldout_sha256"])

if __name__ == "__main__":
    queries = json.load(open(sys.argv[1]))
    print(json.dumps(seal(queries), indent=2, ensure_ascii=False))
