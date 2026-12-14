"""Feedback por TIPO DE EXCECAO (nao contagem de testes) reordena cauda.

Feedback por testes passados FALHOU held-out (@50 3 vs 6,
best_passed=0 em 13/13: nenhum probe passava teste, similaridade ao
"melhor" era arbitraria). Sinal novo: tipo da excecao das falhas do
probe15 (preset-order). Tier2 = todas as falhas AssertionError/Failed
(executou, valor errado); tier1 = misto assert+outra; tier0 = nenhuma
assert (TypeError/NameError/import/timeout: nem executou direito).
Melhor probe = maior tier, empate mais cedo; tier0 => NAO reordena
(sem sinal, sem dano). Cauda pool100 por similaridade ao melhor,
implausiveis por ultimo. Contagem/nomes de testes passados NAO entram
na decisao.

Gate fixado ANTES de implementar/rodar (2026-12-14): preset vs arm,
held-out r8-r14 n=13, budget50, Pool(4) intercalado. PASSOU iff
arm@50>preset@50 AND arm@25>=preset@25 AND difere>=1 AND ancora
preset@50==6 AND probe/assert_probes/reordered>0 AND
launches<=3/instancia. Miss=FALHOU; opt-in, default intacto.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
BUDGET = 50
NAME = "exception-feedback-rerank-heldout"
ARMS = {"preset": {"experimental_preset": "head10_batch25"},
        "arm": {"experimental_exception_feedback_rerank": True,
                    "experimental_oracle_batch": True,
                    "oracle_batch_size": 25}}
THRESHOLDS = {"budget": BUDGET, "arms": list(ARMS),
  "pool": "heldout r8-r13 n=10 + fresh r14 n=3",
  "gate": "arm@50>preset@50 AND arm@25>=preset@25 AND differs>=1 AND preset@50==6 AND mechanism counters>0 AND launches<=3/instance",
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
      "pool_generated": r.get("rerank_pool_generated", 0),
      "exception_probe_tried": r.get("exception_probe_tried", 0),
      "exception_best_tier": r.get("exception_best_tier", 0),
      "exception_assert_probes": r.get("exception_assert_probes", 0),
      "exception_reordered": r.get("exception_reordered", 0),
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
        return {"n": len(rs),
          "verified_at_25": sum(r["verified"] and r["oracle_calls"] <= 25 for r in rs),
          "verified_at_50": sum(r["verified"] for r in rs),
          "pool_generated_sum": sum(r["pool_generated"] for r in rs),
          "exception_probe_tried_sum": sum(r["exception_probe_tried"] for r in rs),
          "exception_best_tier_sum": sum(r["exception_best_tier"] for r in rs),
          "exception_assert_probes_sum": sum(r["exception_assert_probes"] for r in rs),
          "exception_reordered_sum": sum(r["exception_reordered"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "total_launches": sum(r["launches"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs)}
    s = {a: summ(a) for a in ARMS}
    by = {(r["instance_id"], r["arm"]): r for r in rows}
    ids = [j[0].instance_id for j in jobs[::2]]
    differs = sum(by[(i, "arm")]["rendered_seq"]
                  != by[(i, "preset")]["rendered_seq"] for i in ids)
    checks = {
      "arm50_gt": s["arm"]["verified_at_50"] > s["preset"]["verified_at_50"],
      "arm25_ge": s["arm"]["verified_at_25"] >= s["preset"]["verified_at_25"],
      "rendered_differs": differs >= 1,
      "anchor6": s["preset"]["verified_at_50"] == 6,
      "mechanism_gt0": s["arm"]["exception_probe_tried_sum"] > 0 and s["arm"]["exception_assert_probes_sum"] > 0 and s["arm"]["exception_reordered_sum"] > 0,
      "launches_le3": all(r["launches"] <= 3 for r in rows)}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": f"{NAME}-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": s, "checks": checks, "verdict": verdict,
      "limit": "pool r8-r13 reutilizado + r14 fresco; sinal = tipo de excecao das falhas do probe, sem contagem de testes nem rotulo do correto"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(s), checks, "differs", differs, verdict)
if __name__ == "__main__":
    main()
