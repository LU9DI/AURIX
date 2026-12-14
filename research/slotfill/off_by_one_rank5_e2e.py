"""Off-by-one rank intermediario (opt-in), e2e budget 50.

Rank 8 FALHOU por nao-alcance: 0 tentados em n=24, @50 7=7, @25 5=5
(results-off-by-one-2026-12-14.json) -- anti-diluicao perfeita, familia
nunca exercida. Rank 3 (operator-negation/arithmetic/transposition)
falhou por diluicao. Hipotese deste ciclo, variavel unica: rank 5, tier
deletion/none-default/guard (atras de swap2/literal3/helper4, a frente
de anchored6/ingredient7), cap 8/linha inalterado. Calibracao declarada:
a escolha do rank usa o fato medido "rank8 inalcançavel, rank3 dilui"
neste pool; nenhum outro parametro ajustado.

Gate fixado ANTES de rodar (2026-12-14), contra default existente
(@25=5, @50=7, n=24, nao re-rodado): PASSOU iff verified@50 > 7 AND
verified@25 >= 5 AND off_by_one_tried_total > 0 (mecanismo exercido).
Qualquer miss = FALHOU; opt-in de qualquer forma, default intacto.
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

BUDGET = 50
THRESHOLDS = {"budget": BUDGET, "arm": "off_by_one_rank5",
              "baseline_default_existing": {"verified_at_25": 5,
                                            "verified_at_50": 7, "n": 24},
              "gate": "verified@50>7 AND verified@25>=5 AND off_by_one_tried_total>0",
              "fixed_before_running": "2026-12-14"}


def _load(name):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod
    spec.loader.exec_module(mod)
    return mod


def _run(job):
    instance, excluded = job
    from aurix.evaluation.slotfill import (corpus_from_workspace,
                                          propose_slotfill_repair)
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50,
        exclude=["aurix/evaluation/slotfill.py",
                 "aurix/evaluation/experimental_rerank.py", *excluded])
    start = time.perf_counter()
    result = propose_slotfill_repair(
        instance, corpus, confirm=True, max_candidates=BUDGET,
        experimental_off_by_one=True)
    return {"instance_id": instance.instance_id, "status": result["status"],
            "verified": result["status"] == "verified_proposal",
            "oracle_calls": result["candidates_tried"],
            "off_by_one_tried": result["off_by_one_candidates_tried"],
            "proposal_kind": result.get("proposal_kind"),
            "wall_seconds": round(time.perf_counter() - start, 3)}


def main():
    history = _load("run_history.py")
    jobs = [(i, [t] if isinstance(t, str) else list(t))
            for i, t in history.INSTANCES]
    ckpt = pathlib.Path(__file__).parent / ".off_by_one_rank5-checkpoint.jsonl"
    done = {}
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["instance_id"]] = row
    todo = [j for j in jobs if j[0].instance_id not in done]
    print(f"resume: {len(done)} done, {len(todo)} todo", flush=True)
    with multiprocessing.get_context("fork").Pool(4) as w, \
            ckpt.open("a", encoding="utf-8") as fh:
        for row in w.imap_unordered(_run, todo):
            done[row["instance_id"]] = row
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print("done", row["instance_id"], row["verified"],
                  row["oracle_calls"], len(done), flush=True)
    rows = [done[j[0].instance_id] for j in jobs]
    summary = {"n": len(rows),
               "verified_at_25": sum(r["verified"] and r["oracle_calls"] <= 25
                                     for r in rows),
               "verified_at_50": sum(r["verified"] for r in rows),
               "total_oracle_calls": sum(r["oracle_calls"] for r in rows),
               "off_by_one_tried_total": sum(r["off_by_one_tried"] for r in rows),
               "median_wall_seconds": statistics.median(
                   r["wall_seconds"] for r in rows)}
    verdict = "PASSOU" if (summary["verified_at_50"] > 7
                           and summary["verified_at_25"] >= 5
                           and summary["off_by_one_tried_total"] > 0) else "FALHOU"
    report = {"experiment": "off_by_one-rank5-generation-budget50",
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": THRESHOLDS, "rows": rows, "summary": summary,
              "verdict": verdict,
              "limit": "same history pool where rank8 measured 0 tried "
                       "(declared rank calibration, see docstring); "
                       "default baseline from existing exact-position data, "
                       "not re-run; confirmation needs fresh held-out pool"}
    out = pathlib.Path(__file__).parent / \
        "results-off-by-one-rank5-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), verdict)


if __name__ == "__main__":
    main()
