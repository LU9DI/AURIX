"""Batch size25 held-out (vs size10, +-score-band), gate pre-registrado.

Contexto: size25/50 so medido no micro sequencial (wall ratios
0,549/0,792, launches exatos, crash blast radius 1+size); held-out
r8-r14 so tem batch10 (launches 61 vs 577, wall mediano 18,6 vs
34,6s) e rerank+batch10 (58 vs 570, 16,8 vs 35,5s). Falta saber se
size25 entrega no held-out real, onde geracao dilui o ganho de
startup que domina o micro. Default opt-in segue size10 qualquer
que seja o veredito; size25 e explicito (blast radius maior).

Gate fixado ANTES de rodar (2026-12-14), pool r8-r14 n=13, budget
50, 4 bracos (batch10, batch25, rerank_batch10, rerank_batch25)
intercalados no Pool(4): PASSOU iff (a) batch25==batch10 e
rerank_batch25==rerank_batch10 pareado por instancia (@50/@25 via
oracle_calls, execucoes, rendered_seq) E batch10/rerank_batch10
reproduzem rendered_seq+oracle_calls do results-oracle-batch-
rerank-wall-heldout ja commitado (ancora, sem re-rodar default);
(b) launches25 exatos == soma ceil(oracle_calls_i/25) nos dois
pares (sem fallback de crash escondido) e <=0.5*launches10;
(c) wall mediano batch25<=0.95*batch10 E rerank_batch25<=
0.95*rerank_batch10 (micro deu 0,549; held-out dilui, 0.95 e o
minimo p/ recomendar). Miss=FALHOU; default intacto.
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
BUDGET = 50
NAME = "oracle-batch-size25-heldout"
ARMS = {
    "batch10": {"experimental_oracle_batch": True, "oracle_batch_size": 10},
    "batch25": {"experimental_oracle_batch": True, "oracle_batch_size": 25},
    "rerank_batch10": {"experimental_score_band_rerank": True,
                       "experimental_oracle_batch": True,
                       "oracle_batch_size": 10},
    "rerank_batch25": {"experimental_score_band_rerank": True,
                       "experimental_oracle_batch": True,
                       "oracle_batch_size": 25},
}
THRESHOLDS = {"budget": BUDGET, "pool": "heldout r8-r13 n=10 + fresh r14 n=3",
  "arms": list(ARMS),
  "gate": "batch25==batch10 AND rerank_batch25==rerank_batch10 paired "
          "AND anchor vs committed rerank-wall results AND launches25 "
          "exact ceil(calls/25) AND <=0.5x launches10 AND median wall "
          "25<=0.95x10 both pairs",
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
    return (x.INSTANCES + x.INSTANCES_R9 + x.INSTANCES_R10
            + x.INSTANCES_R11 + x.INSTANCES_R12 + h.INSTANCES + f.INSTANCES)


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
      "oracle_calls": r["candidates_tried"],
      "executions": r.get("oracle_test_executions", 0),
      "launches": r.get("oracle_subprocess_launches", 0),
      "rendered_seq": [c["rendered"] for c in r["candidate_records"]],
      "proposal_kind": r.get("proposal_kind"),
      "wall_seconds": round(time.perf_counter() - t, 3)}


def main():
    pool = _pool()
    jobs = []
    for i, inst in enumerate(pool):
        arms = list(ARMS)
        jobs += [(inst, a) for a in arms[i % 4:] + arms[:i % 4]]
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
        return {"n": len(rs),
          "verified_at_25": sum(r["verified"] and r["oracle_calls"] <= 25 for r in rs),
          "verified_at_50": sum(r["verified"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "total_executions": sum(r["executions"] for r in rs),
          "total_launches": sum(r["launches"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs),
          "total_wall_seconds": round(sum(r["wall_seconds"] for r in rs), 3)}

    s = {a: summ(a) for a in ARMS}
    by = {(r["instance_id"], r["arm"]): r for r in rows}
    ids = {r["instance_id"] for r in rows}

    def paired_equal(a, b):
        return all(
            by[(i, a)]["verified"] == by[(i, b)]["verified"]
            and by[(i, a)]["oracle_calls"] == by[(i, b)]["oracle_calls"]
            and by[(i, a)]["executions"] == by[(i, b)]["executions"]
            and by[(i, a)]["rendered_seq"] == by[(i, b)]["rendered_seq"]
            for i in ids)

    anchor = json.loads((pathlib.Path(__file__).parent /
        "results-oracle-batch-rerank-wall-heldout-2026-12-14.json")
        .read_text(encoding="utf-8"))["rows"]
    anch = {(r["instance_id"], r["arm"]): r for r in anchor}

    def anchored(new, old):
        return all(by[(i, new)]["oracle_calls"] == anch[(i, old)]["oracle_calls"]
                   and by[(i, new)]["rendered_seq"] == anch[(i, old)]["rendered_seq"]
                   for i in ids)

    def launches_exact(arm, size):
        return all(by[(i, arm)]["launches"]
                   == math.ceil(by[(i, arm)]["oracle_calls"] / size)
                   for i in ids)

    checks = {
        "batch25_eq_batch10": paired_equal("batch25", "batch10"),
        "rerank_batch25_eq_rerank_batch10": paired_equal(
            "rerank_batch25", "rerank_batch10"),
        "anchor_batch10": anchored("batch10", "batch"),
        "anchor_rerank_batch10": anchored("rerank_batch10", "rerank_batch"),
        "launches25_exact": launches_exact("batch25", 25)
            and launches_exact("rerank_batch25", 25),
        "launches25_half": s["batch25"]["total_launches"]
            <= 0.5 * s["batch10"]["total_launches"]
            and s["rerank_batch25"]["total_launches"]
            <= 0.5 * s["rerank_batch10"]["total_launches"],
        "wall_batch25": s["batch25"]["median_wall_seconds"]
            <= 0.95 * s["batch10"]["median_wall_seconds"],
        "wall_rerank_batch25": s["rerank_batch25"]["median_wall_seconds"]
            <= 0.95 * s["rerank_batch10"]["median_wall_seconds"],
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": f"{NAME}-r8-r14-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": s, "checks": checks,
      "wall_ratios": {
          "batch25_over_batch10": round(s["batch25"]["median_wall_seconds"] / s["batch10"]["median_wall_seconds"], 4),
          "rerank_batch25_over_rerank_batch10": round(s["rerank_batch25"]["median_wall_seconds"] / s["rerank_batch10"]["median_wall_seconds"], 4)},
      "verdict": verdict,
      "limit": "r8-r13 reused + r14 fresh; wall pool4 sob contencao, "
               "bracos intercalados; size25 nunca medido neste pool; "
               "default opt-in segue size10"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(s), checks, report["wall_ratios"], verdict)


if __name__ == "__main__":
    main()
