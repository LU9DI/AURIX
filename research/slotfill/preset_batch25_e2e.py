"""Preset opt-in batch25, held-out r8-r14, budget 50.

Consolidacao preset/API: batch25 (PASSOU held-out r8-r14: igualdade
pareada, launches 25/24 vs 61/58 size10, wall mediano ratios
0,787/0,945) hoje exige 2 flags soltas (experimental_oracle_batch
+ oracle_batch_size=25) e so existe nomeado dentro do combo
head10_batch25. Preset experimental_preset="batch25" liga
exatamente batch+size25 na ordem default, sem re-rank; desconhecido
ou combinado com flag experimental explicita/sizing nao-default =
ValueError fail-closed. Default intacto, sem cobertura nova.

Gate fixado ANTES de implementar/rodar (2026-12-14): bracos preset
vs flags explicitas, pool r8-r14 n=13, budget50, Pool(4)
intercalado. PASSOU iff igualdade pareada total (verified,
oracle_calls, execucoes, launches, rendered_seq) E verified@50==4
nos dois (ancora ordem default dos ciclos round/strip) E launches
exatos ceil(calls/25) E preset registrado "batch25". Miss=FALHOU.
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
NAME = "preset-batch25-heldout"
ARMS = {"explicit": {"experimental_oracle_batch": True,
                     "oracle_batch_size": 25},
        "preset": {"experimental_preset": "batch25"}}
THRESHOLDS = {"budget": BUDGET, "arms": list(ARMS),
  "pool": "heldout r8-r13 n=10 + fresh r14 n=3",
  "gate": "paired equality all AND verified@50==4 both AND launches exact ceil(calls/25)",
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
      "verified": r["status"] == "verified_proposal", "status": r["status"],
      "oracle_calls": r["candidates_tried"],
      "executions": r.get("oracle_test_executions", 0),
      "launches": r.get("oracle_subprocess_launches", 0),
      "preset": r.get("experimental_preset"),
      "rendered_seq": [c["rendered"] for c in r["candidate_records"]],
      "wall_seconds": round(time.perf_counter() - t, 3)}
def main():
    jobs = []
    for i, inst in enumerate(_pool()):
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
                  row["oracle_calls"], row["launches"], len(done), flush=True)
    rows = [done[(j[0].instance_id, j[1])] for j in jobs]
    def summ(arm):
        rs = [r for r in rows if r["arm"] == arm]
        return {"n": len(rs), "verified_at_50": sum(r["verified"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "total_launches": sum(r["launches"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs)}
    s = {a: summ(a) for a in ARMS}
    by = {(r["instance_id"], r["arm"]): r for r in rows}
    ids = [j[0].instance_id for j in jobs[::2]]
    checks = {
      "paired_equal": all(by[(i, "preset")][k] == by[(i, "explicit")][k]
          for i in ids for k in ("verified", "oracle_calls", "executions",
                                 "launches", "rendered_seq")),
      "anchor4": all(s[a]["verified_at_50"] == 4 for a in ARMS),
      "launches_exact": all(r["launches"] == math.ceil(r["oracle_calls"] / 25)
                            for r in rows),
      "preset_recorded": all(by[(i, "preset")]["preset"] == "batch25"
                             for i in ids)}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": f"{NAME}-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": s, "checks": checks, "verdict": verdict,
      "limit": "pool reutilizado; preset e consolidacao de batch25 ja aprovado, "
               "igualdade por construcao esperada, ancora guarda regressao"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(s), checks, verdict)
if __name__ == "__main__":
    main()
