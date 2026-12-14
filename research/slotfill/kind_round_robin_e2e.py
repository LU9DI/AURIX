"""Ranking kind-round-robin (opt-in), held-out r8-r13, budget 50.

Troca de eixo apos 4 familias late-slot 4=4: nao gera candidato novo,
reordena os primeiros 100 em ordem default por round-robin de ``kind``
(ordem de primeira aparicao, ordem interna preservada; plausiveis antes
de implausiveis), verifica ate 50. Distinto de score-bands (score) e
das familias (geracao): diversidade semantica de mecanismo no topo.
Pool r8-r13 n=10 reutilizado (contaminacao declarada: desenho calibrado
no agregado anterior, nao em rotulo/instancia; ranking nunca medido).

Gate fixado ANTES de rodar (2026-12-14), default mesmo pool/budget/
corpus: PASSOU iff arm@50>default@50 AND arm@25>=default@25 AND
sequencia de kinds tentados difere do default em >=1 instancia.
Miss=FALHOU; opt-in, sem claim, default intacto.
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
THRESHOLDS = {"budget": BUDGET, "arm": "kind_round_robin_pool100",
  "pool": "heldout r8-r13 n=10",
  "gate": "arm@50>default@50 AND arm@25>=default@25 AND kind_seq_differs>=1",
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
    return (x.INSTANCES + x.INSTANCES_R9 + x.INSTANCES_R10
            + x.INSTANCES_R11 + x.INSTANCES_R12 + h.INSTANCES)
def _run(job):
    instance, arm = job
    from aurix.evaluation.slotfill import corpus_from_workspace, propose_slotfill_repair
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(root, limit=50, exclude=[
        "aurix/evaluation/slotfill.py", "aurix/evaluation/experimental_rerank.py"])
    t = time.perf_counter()
    r = propose_slotfill_repair(instance, corpus, confirm=True,
        max_candidates=BUDGET, experimental_kind_round_robin=(arm == "arm"))
    return {"instance_id": instance.instance_id, "arm": arm,
      "verified": r["status"] == "verified_proposal",
      "oracle_calls": r["candidates_tried"],
      "kind_seq": [c["kind"] for c in r["candidate_records"]],
      "proposal_kind": r.get("proposal_kind"),
      "wall_seconds": round(time.perf_counter() - t, 3)}
def main():
    jobs = [(i, a) for i in _pool() for a in ("default", "arm")]
    ckpt = pathlib.Path(__file__).parent / ".kind_round_robin-checkpoint.jsonl"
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
                  row["oracle_calls"], len(done), flush=True)
    rows = [done[(j[0].instance_id, j[1])] for j in jobs]
    def summ(arm):
        rs = [r for r in rows if r["arm"] == arm]
        return {"n": len(rs),
          "verified_at_25": sum(r["verified"] and r["oracle_calls"] <= 25 for r in rs),
          "verified_at_50": sum(r["verified"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs)}
    d, a = summ("default"), summ("arm")
    differs = sum(1 for i in _pool()
        if done[(i.instance_id, "arm")]["kind_seq"] != done[(i.instance_id, "default")]["kind_seq"])
    verdict = "PASSOU" if (a["verified_at_50"] > d["verified_at_50"]
        and a["verified_at_25"] >= d["verified_at_25"] and differs >= 1) else "FALHOU"
    report = {"experiment": "kind-round-robin-pool100-heldout-r8-r13-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": {"default": d, "arm": a,
        "kind_seq_differs_instances": differs}, "verdict": verdict,
      "limit": "r8-r13 reused; design calibrated on prior aggregates, "
               "not per-instance labels; ranking never measured here"}
    out = pathlib.Path(__file__).parent / "results-kind-round-robin-heldout-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"]), verdict)
if __name__ == "__main__":
    main()
