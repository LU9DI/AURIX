"""Batch25 + outros reranks (kind-rr/head10) held-out, gate pre-reg.

Contexto: batch so combina com score-band; kind_round_robin,
min_edit, line_round_robin, kind_rr_head10 e diversity levantam
ValueError (fail-closed) porque o caminho de pool deles verifica
candidato a candidato fora do verify_entries. Dos cinco, so
kind_round_robin (PASSOU, @25 4 vs 1 n=10) e kind_rr_head10
(PASSOU, @25 3 vs 1, @50 6 vs 4, oracle 505 vs 577 n=13) tem ganho
medido; min_edit/diversity/line FALHARAM nos gates deles. Combinar
batch com os dois aprovados e o candidato a melhor opt-in
(ordem melhor + launches cortados); os tres reprovados ganham so
igualdade unitaria, sem claim.

Gate fixado ANTES de implementar/rodar (2026-12-14), pool r8-r14
n=13, budget 50, 4 bracos intercalados Pool(4): head10,
head10_batch25, kindrr, kindrr_batch25. PASSOU iff (a) combo==
rerank sequencial pareado por instancia nos dois pares
(oracle_calls, execucoes, rendered_seq, verified); (b) head10
reproduz rendered_seq+oracle_calls do results-kind-rr-head10-
heldout commitado (ancora); (c) launches combo exatos
ceil(oracle_calls_i/25) e total <=0.10*oracle_calls do par
sequencial; (d) wall mediano combo<=0.75*sequencial nos dois
pares (batch10 cortou wall ~0,47x vs default; sequencial aqui e
o rerank puro). Miss=FALHOU e combinacao volta a fail-closed;
late-slots seguem fail-closed sempre; default intacto.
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
NAME = "oracle-batch-other-reranks-heldout"
ARMS = {
    "head10": {"experimental_kind_rr_head10": True},
    "head10_batch25": {"experimental_kind_rr_head10": True,
                       "experimental_oracle_batch": True,
                       "oracle_batch_size": 25},
    "kindrr": {"experimental_kind_round_robin": True},
    "kindrr_batch25": {"experimental_kind_round_robin": True,
                       "experimental_oracle_batch": True,
                       "oracle_batch_size": 25},
}
THRESHOLDS = {"budget": BUDGET, "pool": "heldout r8-r13 n=10 + fresh r14 n=3",
  "arms": list(ARMS),
  "gate": "combo==sequential paired both pairs AND anchor head10 vs "
          "committed results AND launches exact ceil(calls/25) AND "
          "<=0.10x sequential calls AND median wall combo<=0.75x "
          "sequential both pairs",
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
        "results-kind-rr-head10-heldout-2026-12-14.json")
        .read_text(encoding="utf-8"))["rows"]
    anch = {(r["instance_id"], r["arm"]): r for r in anchor}

    def launches_exact(arm):
        return all(by[(i, arm)]["launches"]
                   == math.ceil(by[(i, arm)]["oracle_calls"] / 25)
                   for i in ids)

    checks = {
        "head10_batch25_eq_head10": paired_equal("head10_batch25", "head10"),
        "kindrr_batch25_eq_kindrr": paired_equal("kindrr_batch25", "kindrr"),
        "anchor_head10": all(
            by[(i, "head10")]["oracle_calls"] == anch[(i, "arm")]["oracle_calls"]
            and by[(i, "head10")]["rendered_seq"] == anch[(i, "arm")]["rendered_seq"]
            for i in ids),
        "launches_exact": launches_exact("head10_batch25")
            and launches_exact("kindrr_batch25"),
        "launches_tenth": s["head10_batch25"]["total_launches"]
            <= 0.10 * s["head10"]["total_oracle_calls"]
            and s["kindrr_batch25"]["total_launches"]
            <= 0.10 * s["kindrr"]["total_oracle_calls"],
        "wall_head10": s["head10_batch25"]["median_wall_seconds"]
            <= 0.75 * s["head10"]["median_wall_seconds"],
        "wall_kindrr": s["kindrr_batch25"]["median_wall_seconds"]
            <= 0.75 * s["kindrr"]["median_wall_seconds"],
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": f"{NAME}-r8-r14-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": s, "checks": checks,
      "wall_ratios": {
          "head10_batch25_over_head10": round(s["head10_batch25"]["median_wall_seconds"] / s["head10"]["median_wall_seconds"], 4),
          "kindrr_batch25_over_kindrr": round(s["kindrr_batch25"]["median_wall_seconds"] / s["kindrr"]["median_wall_seconds"], 4)},
      "verdict": verdict,
      "limit": "r8-r13 reused + r14 fresh; wall pool4 sob contencao, "
               "bracos intercalados; min_edit/diversity/line so "
               "igualdade unitaria, sem claim; default intacto"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(s), checks, report["wall_ratios"], verdict)


if __name__ == "__main__":
    main()
