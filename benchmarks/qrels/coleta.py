#!/usr/bin/env python3
"""Coleta de qrels reais — pool cego, dupla anotação, adjudicação.

Nenhum julgamento é inventado aqui: a ferramenta só (1) gera a folha de
anotação cega a partir de um pool real fornecido, (2) ingere folhas
preenchidas por anotadores humanos identificados, (3) mede concordância
(kappa de Cohen) e lista divergências para adjudicação, e (4) emite o
queries.json no formato de selar.py apenas com julgamentos adjudicados
ou consensuais. Documento sem consent_basis LGPD válido não entra no
pool (consent_basis.py, fail-closed).

Pool de entrada (JSONL, um candidato por linha):
  {"query_id","query","doc_id","titulo","trecho","consent_basis":{...}}
Campos de sistema/rank/score são recusados: anotação é cega.

Folha gerada (JSONL): mesmos campos + "grau": null, "anotador": null,
ordem embaralhada deterministicamente por hash(query_id, doc_id).

Ingestão: >=1 folha preenchida; grau 0-3 e anotador obrigatórios.
Par (query, doc) com graus divergentes vai para adjudicação e NÃO entra
no queries.json até vir um registro {"adjudicado": true, "grau": g,
"anotador": nome} para o mesmo par.
"""
import hashlib
import json
import sys
from collections import defaultdict

import importlib.util
from pathlib import Path


def _sibling(name):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate_consent = _sibling("consent_basis").validate
_selar = _sibling("selar")
DEV_MIN, HELDOUT_MIN, split = _selar.DEV_MIN, _selar.HELDOUT_MIN, _selar.split

CAMPOS_CEGOS = {"sistema", "rank", "score", "posicao", "modelo", "run_id"}


def _key(row):
    return (row["query_id"], row["doc_id"])


def gerar_folha(pool):
    """Valida o pool e devolve a folha cega (grau/anotador vazios)."""
    errs, vistos = [], set()
    for r in pool:
        if CAMPOS_CEGOS & set(r):
            errs.append(f"{_key(r)}: campo não-cego {sorted(CAMPOS_CEGOS & set(r))}")
        if _key(r) in vistos:
            errs.append(f"{_key(r)}: candidato duplicado no pool")
        vistos.add(_key(r))
        for e in validate_consent(r):
            errs.append(f"{r.get('doc_id')}: {e}")
        if not r.get("query") or not (r.get("titulo") or r.get("trecho")):
            errs.append(f"{_key(r)}: query/titulo/trecho ausente")
    if errs:
        raise ValueError("; ".join(sorted(set(errs))))
    folha = [{k: r[k] for k in ("query_id", "query", "doc_id", "titulo", "trecho")
              if k in r} | {"grau": None, "anotador": None} for r in pool]
    folha.sort(key=lambda r: hashlib.sha256(
        f"{r['query_id']}\0{r['doc_id']}".encode()).hexdigest())
    return folha


def kappa(pares):
    """Kappa de Cohen sobre [(grau_a, grau_b)] graus 0-3; None se vazio."""
    if not pares:
        return None
    n = len(pares)
    po = sum(a == b for a, b in pares) / n
    ca = [sum(a == g for a, _ in pares) / n for g in range(4)]
    cb = [sum(b == g for _, b in pares) / n for g in range(4)]
    pe = sum(x * y for x, y in zip(ca, cb))
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def ingerir(folhas):
    """Folhas preenchidas -> (queries p/ selar.py, relatório).

    Divergência sem adjudicação fica fora das queries e listada no
    relatório; nada é resolvido por média nem por chute.
    """
    julg = defaultdict(list)   # (qid, doc) -> [(anotador, grau)]
    adjud = {}
    queries_txt = {}
    for folha in folhas:
        for r in folha:
            if r.get("grau") not in (0, 1, 2, 3) or not r.get("anotador"):
                raise ValueError(f"{_key(r)}: grau 0-3 e anotador obrigatórios")
            queries_txt[r["query_id"]] = r.get("query", "")
            if r.get("adjudicado"):
                adjud[_key(r)] = (r["anotador"], r["grau"])
            else:
                julg[_key(r)].append((r["anotador"], r["grau"]))
    por_query, divergentes, pares_kappa = defaultdict(list), [], []
    for (qid, doc), votos in sorted(julg.items()):
        graus = {g for _, g in votos}
        if len(votos) >= 2:
            pares_kappa.append((votos[0][1], votos[1][1]))
        if (qid, doc) in adjud:
            nome, grau = adjud[(qid, doc)]
            por_query[qid].append({"doc_id": doc, "grau": grau,
                                   "anotadores": [n for n, _ in votos] + [nome]})
        elif len(graus) == 1:
            por_query[qid].append({"doc_id": doc, "grau": votos[0][1],
                                   "anotadores": [n for n, _ in votos]})
        else:
            divergentes.append({"query_id": qid, "doc_id": doc,
                                "votos": votos})
    queries = [{"query_id": qid, "query": queries_txt.get(qid, ""),
                "julgamentos": js} for qid, js in sorted(por_query.items())]
    dev, held = split(queries) if queries else ([], [])
    rel = {"queries_prontas": len(queries), "dev_n": len(dev),
           "heldout_n": len(held),
           "faltam_dev": max(0, DEV_MIN - len(dev)),
           "faltam_heldout": max(0, HELDOUT_MIN - len(held)),
           "divergentes_sem_adjudicacao": divergentes,
           "kappa_2_primeiros_anotadores": kappa(pares_kappa),
           "pares_dupla_anotacao": len(pares_kappa)}
    return queries, rel


def _load_jsonl(path):
    return [json.loads(linha) for linha in open(path, encoding="utf-8")
            if linha.strip()]


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "folha":
        for r in gerar_folha(_load_jsonl(sys.argv[2])):
            print(json.dumps(r, ensure_ascii=False))
    elif cmd == "ingerir":
        queries, rel = ingerir([_load_jsonl(p) for p in sys.argv[2:]])
        json.dump(queries, open("queries.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(json.dumps(rel, ensure_ascii=False, indent=2))
    else:
        sys.exit("uso: coleta.py folha pool.jsonl | ingerir folha1.jsonl [...]")
