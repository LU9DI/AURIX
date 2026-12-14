"""Oraculo batch opt-in, held-out r8-r14, budget 50.

Eixo custo de verificacao: default lanca 1 subprocesso Python por
candidato (startup+import pagos 577x no pool). Batch verifica ate 10
candidatos num subprocesso unico, parando no 1o que passa (ordem e
parada identicas), isolamento por candidato (subdir proprio, modulos/
cwd/env restaurados) e fallback individual se o batch travar/crashar/
protocolo invalido. Baseline/spectrum intactos. Metrica deterministica
= lancamentos de subprocesso do oraculo de candidatos, nao wall (ruido
de CPU compartilhada; wall so reportado). Pool r8-r13 reutilizado
(contaminacao declarada) + r14 fresco n=3.

Gate fixado ANTES de rodar (2026-12-14), default mesmo pool/budget/corpus:
PASSOU iff arm@50==default@50 AND oracle_calls iguais AND execucoes
iguais AND rendered_seq identica por instancia AND
launches_arm <= 0.25*launches_default. Miss=FALHOU; opt-in, default intacto.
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
FLAG = "experimental_oracle_batch"
COUNTER = "oracle_subprocess_launches"
NAME = "oracle-batch"
THRESHOLDS = {"budget": BUDGET, "arm": NAME,
  "pool": "heldout r8-r13 n=10 + fresh r14 n=3",
  "gate": "arm@50==default@50 AND oracle_calls equal AND executions equal AND rendered_seq identical AND launches<=0.25*default",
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
        max_candidates=BUDGET, **{FLAG: arm == "arm"})
    return {"instance_id": instance.instance_id, "arm": arm,
      "verified": r["status"] == "verified_proposal",
      "oracle_calls": r["candidates_tried"],
      "executions": r.get("oracle_test_executions", 0),
      "launches": r.get(COUNTER, 0),
      "rendered_seq": [c["rendered"] for c in r["candidate_records"]],
      "proposal_kind": r.get("proposal_kind"),
      "wall_seconds": round(time.perf_counter() - t, 3)}
def main():
    jobs = [(i, a) for i in _pool() for a in ("default", "arm")]
    ckpt = pathlib.Path(__file__).parent / f".{NAME}-checkpoint.jsonl"
    done = {}
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[(r["instance_id"], r["arm"])] = r
    todo = [j for j in jobs if (j[0].instance_id, j[1]) not in done]
    print(f"resume: {len(done)} done, {len(todo)} todo", flush=True)
    with multiprocessing.get_context("fork").Pool(4) as w, ckpt.open("a", encoding="utf-8") as fh:
        for row in w.imap_unordered(_run, todo):
            done[(row["instance_id"], row["arm"])] = row
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print("done", row["instance_id"], row["arm"], row["verified"],
                  row["oracle_calls"], row["executions"], len(done), flush=True)
    rows = [done[(j[0].instance_id, j[1])] for j in jobs]
    def summ(arm):
        rs = [r for r in rows if r["arm"] == arm]
        return {"n": len(rs),
          "verified_at_25": sum(r["verified"] and r["oracle_calls"] <= 25 for r in rs),
          "verified_at_50": sum(r["verified"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "total_executions": sum(r["executions"] for r in rs),
          "total_launches": sum(r["launches"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs)}
    d, a = summ("default"), summ("arm")
    by = {(r["instance_id"], r["arm"]): r for r in rows}
    differs = sum(by[(i, "arm")]["rendered_seq"] != by[(i, "default")]["rendered_seq"]
                  for i in {r["instance_id"] for r in rows})
    verdict = "PASSOU" if (a["verified_at_50"] == d["verified_at_50"]
        and a["total_oracle_calls"] == d["total_oracle_calls"]
        and a["total_executions"] == d["total_executions"]
        and differs == 0
        and a["total_launches"] <= 0.25 * d["total_launches"]) else "FALHOU"
    report = {"experiment": f"{NAME}-heldout-r8-r14-budget50",
      "rendered_seq_differs": differs,
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": {"default": d, "arm": a}, "verdict": verdict,
      "limit": "r8-r13 reused + r14 fresh; design from APR prior, "
               "not per-instance labels; mechanism never measured here"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-heldout-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"]), "differs", differs, verdict)
if __name__ == "__main__":
    main()
