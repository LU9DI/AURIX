"""Batch pos-fix: wall held-out + combinacao score-band rerank, gate pre-reg.

Contexto: batch10 held-out r8-r14 PASSOU em launches (61 vs 577) mas
wall mediano pool4 foi MAIOR (57,0 vs 43,7s, ratio 1,30) por
invalidate_caches()/candidato no runner; fix spec_from_file_location +
timeout SIGALRM/candidato entraram depois e o micro sequencial passou
(2,17 vs 17,42s). Falta remediar o wall no held-out pos-fix. Alem
disso batch hoje rejeita qualquer rerank (fail-closed); o score-band e
o unico rerank com ganho medido (@25) e combin-lo com batch e o
candidato natural a melhor opt-in, mantendo fail-closed nos demais.

Gate fixado ANTES de implementar/rodar (2026-12-14), pool r8-r14 n=13,
budget 50, 4 bracos (default, batch10, rerank, rerank+batch10) jobs
intercalados deterministicamente no Pool(4) p/ balancear contencao:
PASSOU iff (a) batch==default e rerank+batch==rerank em @50, @25,
oracle_calls, execucoes e rendered_seq por instancia; (b) launches
batch<=0.25*default e rerank+batch<=0.25*rerank; (c) wall mediano
batch<=0.90*default E rerank+batch<=0.90*rerank (reversao do 1,30
pre-fix; micro pos-fix ratio 0,125 no oraculo puro, geracao dilui).
Miss=FALHOU; opt-in, default intacto, sem claim alem do medido.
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
NAME = "oracle-batch-rerank-wall"
ARMS = {
    "default": {},
    "batch": {"experimental_oracle_batch": True},
    "rerank": {"experimental_score_band_rerank": True},
    "rerank_batch": {"experimental_score_band_rerank": True,
                     "experimental_oracle_batch": True},
}
THRESHOLDS = {"budget": BUDGET, "pool": "heldout r8-r13 n=10 + fresh r14 n=3",
  "arms": list(ARMS),
  "gate": "batch==default AND rerank_batch==rerank (@50/@25/oracle/"
          "executions/rendered) AND launches<=0.25x paired AND "
          "median wall batch<=0.90*default AND rerank_batch<=0.90*rerank",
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
    # Interleave arms round-robin (rotating start per instance) so pool
    # contention/time drift hits every arm alike.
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

    checks = {
        "batch_eq_default": paired_equal("batch", "default"),
        "rerank_batch_eq_rerank": paired_equal("rerank_batch", "rerank"),
        "launches_batch": s["batch"]["total_launches"] <= 0.25 * s["default"]["total_launches"],
        "launches_rerank_batch": s["rerank_batch"]["total_launches"] <= 0.25 * s["rerank"]["total_launches"],
        "wall_batch": s["batch"]["median_wall_seconds"] <= 0.90 * s["default"]["median_wall_seconds"],
        "wall_rerank_batch": s["rerank_batch"]["median_wall_seconds"] <= 0.90 * s["rerank"]["median_wall_seconds"],
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": f"{NAME}-heldout-r8-r14-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": s, "checks": checks,
      "wall_ratios": {
          "batch_over_default": round(s["batch"]["median_wall_seconds"] / s["default"]["median_wall_seconds"], 4),
          "rerank_batch_over_rerank": round(s["rerank_batch"]["median_wall_seconds"] / s["rerank"]["median_wall_seconds"], 4)},
      "verdict": verdict,
      "limit": "r8-r13 reused + r14 fresh; wall pool4 sob contencao de "
               "maquina compartilhada, bracos intercalados; mecanismo "
               "nunca medido neste pool"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-heldout-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(s), checks, report["wall_ratios"], verdict)


if __name__ == "__main__":
    main()
