"""Batch25+head10 continuacao alem do pool (budget150), gate pre-reg.

Contexto: budget50 held-out nunca sai do pool de 100 dos reranks
kind/min-edit/line/head10/diversity; o caminho novo de continuacao
batched (verify_entries(entries) apos pool esgotado) so tem teste
unitario smoke. Falta evidencia e2e de que continuacao batched ==
sequencial quando o orcamento passa do pool.

Gate fixado ANTES de rodar (2026-12-14): 4 primeiras instancias
r8-r14 nao verificadas @50 pelo head10 (query-mask, duplicate-
fields, endpoint-alias, remote-override), budget 150, bracos
head10 vs head10_batch25 intercalados Pool(4). PASSOU iff (a)
igualdade pareada (oracle_calls, execucoes, rendered_seq,
verified); (b) candidates_tried>100 em todas (continuacao de fato
exercitada; verificar dentro do pool = gate nao exercitado =
FALHOU) e rerank_pool_generated==100; (c) launches combo exatos
ceil(oracle_calls_i/25); (d) wall mediano combo<=0.75*sequencial.
Miss=FALHOU; default intacto, opt-in.
"""
from __future__ import annotations

import importlib.util
import json
import math
import multiprocessing
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
BUDGET = 150
NAME = "oracle-batch-continuation-heldout"
IDS = ["aegis-query-mask-6d00c6a", "aegis-duplicate-fields-d08a7a9",
       "aegis-endpoint-alias-a13c7d4", "aegis-remote-override-a1ed52e"]
ARMS = {
    "head10": {"experimental_kind_rr_head10": True},
    "head10_batch25": {"experimental_kind_rr_head10": True,
                       "experimental_oracle_batch": True,
                       "oracle_batch_size": 25},
}
THRESHOLDS = {"budget": BUDGET, "instances": IDS, "arms": list(ARMS),
  "gate": "paired equality AND tried>100 all AND pool_generated==100 "
          "AND launches exact ceil(calls/25) AND median wall "
          "combo<=0.75x sequential",
  "fixed_before_running": "2026-12-14"}


def _load(name):
    p = pathlib.Path(__file__).parent / name
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m


def _pool():
    x, h = _load("run_heldout_xrepo.py"), _load("run_heldout_r13.py")
    f = _load("kind_round_robin_fresh_e2e.py")
    all_ = (x.INSTANCES + x.INSTANCES_R9 + x.INSTANCES_R10
            + x.INSTANCES_R11 + x.INSTANCES_R12 + h.INSTANCES + f.INSTANCES)
    by = {i.instance_id: i for i in all_}
    return [by[i] for i in IDS]


def _run(job):
    instance, arm = job
    from aurix.evaluation.slotfill import corpus_from_workspace, propose_slotfill_repair
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(root, limit=50, exclude=[
        "aurix/evaluation/slotfill.py", "aurix/evaluation/experimental_rerank.py"])
    t = time.perf_counter()
    r = propose_slotfill_repair(instance, corpus, confirm=True,
        max_candidates=BUDGET, **ARMS[arm])
    return {"instance_id": instance.instance_id, "arm": arm,
      "verified": r["status"] == "verified_proposal",
      "status": r["status"],
      "oracle_calls": r["candidates_tried"],
      "executions": r.get("oracle_test_executions", 0),
      "launches": r.get("oracle_subprocess_launches", 0),
      "rerank_pool_generated": r.get("rerank_pool_generated", 0),
      "rendered_seq": [c["rendered"] for c in r["candidate_records"]],
      "proposal_kind": r.get("proposal_kind"),
      "wall_seconds": round(time.perf_counter() - t, 3)}


def main():
    pool = _pool()
    jobs = []
    for i, inst in enumerate(pool):
        arms = list(ARMS)
        jobs += [(inst, a) for a in arms[i % 2:] + arms[:i % 2]]
    ckpt = pathlib.Path(__file__).parent / f".{NAME}-checkpoint.jsonl"
    done = {}
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[(r["instance_id"], r["arm"])] = r
    todo = [j for j in jobs if (j[0].instance_id, j[1]) not in done]
    print(f"resume: {len(done)} done, {len(todo)} todo", flush=True)
    with multiprocessing.get_context("fork").Pool(4) as w, \
            ckpt.open("a", encoding="utf-8") as fh:
        for row in w.imap_unordered(_run, todo):
            done[(row["instance_id"], row["arm"])] = row
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print("done", row["instance_id"], row["arm"], row["verified"],
                  row["oracle_calls"], row["launches"],
                  round(row["wall_seconds"], 1), len(done), flush=True)
    rows = [done[(j[0].instance_id, j[1])] for j in jobs]

    def summ(arm):
        rs = [r for r in rows if r["arm"] == arm]
        return {"n": len(rs), "verified": sum(r["verified"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "total_launches": sum(r["launches"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs),
          "total_wall_seconds": round(sum(r["wall_seconds"] for r in rs), 3)}

    s = {a: summ(a) for a in ARMS}
    by = {(r["instance_id"], r["arm"]): r for r in rows}
    checks = {
        "paired_equal": all(
            by[(i, "head10_batch25")][k] == by[(i, "head10")][k]
            for i in IDS
            for k in ("verified", "oracle_calls", "executions",
                      "rendered_seq")),
        "continuation_exercised": all(
            by[(i, a)]["oracle_calls"] > 100
            and by[(i, a)]["rerank_pool_generated"] == 100
            for i in IDS for a in ARMS),
        "launches_exact": all(
            by[(i, "head10_batch25")]["launches"]
            == math.ceil(by[(i, "head10_batch25")]["oracle_calls"] / 25)
            for i in IDS),
        "wall": s["head10_batch25"]["median_wall_seconds"]
            <= 0.75 * s["head10"]["median_wall_seconds"],
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": f"{NAME}-budget150",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": s, "checks": checks,
      "wall_ratio": round(s["head10_batch25"]["median_wall_seconds"]
                          / s["head10"]["median_wall_seconds"], 4),
      "verdict": verdict,
      "limit": "4 instancias nao verificadas @50, budget150; wall "
               "pool4 sob contencao; default intacto"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(s), checks, report["wall_ratio"], verdict)


if __name__ == "__main__":
    main()
