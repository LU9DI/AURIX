"""Strip-toggle slot tardio pos-40 (opt-in), held-out r8-r14, budget 50.

Nova familia geracao/cobertura: erro de normalizacao de espacos --
remove ``.strip()`` sem argumentos existente (inclusive em cadeia)
ou anexa ``.strip()`` a valor return/assign Name/Attribute/
Subscript/Call/str, cap1/linha; nenhum stream gera (antonym troca
upper/lower/startswith/endswith/lstrip/rstrip/keys/values mas nao
insere/remove strip; helper so helpers do alvo). Agendamento
herdado: primeiros 40=default, posicoes 41,43,45,47,49. Pool
r8-r13 reutilizado (contaminacao declarada) + r14 fresco n=3;
desenho nao calibrado em rotulo/instancia. Round-toggle do ciclo
anterior FALHOU (4=4, tried20): cobertura numerica nao converteu;
aqui eixo texto/metodo, sem reordenar o default.

Gate fixado ANTES de rodar (2026-12-14), default mesmo pool/budget/
corpus: PASSOU iff arm@50>default@50 AND arm@25>=default@25 AND
tried>0 AND toda ordem strip_toggle >40. Miss=FALHOU; opt-in.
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
THRESHOLDS = {"budget": BUDGET, "arm": "strip_toggle_late_slot_pos40",
  "pool": "heldout r8-r13 n=10 + fresh r14 n=3",
  "gate": "arm@50>default@50 AND arm@25>=default@25 AND tried>0 AND min_order>40",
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
        max_candidates=BUDGET, experimental_strip_toggle_late_slot=(arm == "arm"))
    return {"instance_id": instance.instance_id, "arm": arm,
      "verified": r["status"] == "verified_proposal",
      "oracle_calls": r["candidates_tried"],
      "strip_toggle_tried": r["strip_toggle_candidates_tried"],
      "strip_toggle_orders": [c["order"] for c in r["candidate_records"] if c["kind"]=="strip_toggle_edit"],
      "proposal_kind": r.get("proposal_kind"),
      "wall_seconds": round(time.perf_counter() - t, 3)}
def main():
    jobs = [(i, a) for i in _pool() for a in ("default", "arm")]
    ckpt = pathlib.Path(__file__).parent / ".strip_toggle_late_slot-checkpoint.jsonl"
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
          "strip_toggle_tried_total": sum(r["strip_toggle_tried"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs)}
    d, a = summ("default"), summ("arm")
    verdict = "PASSOU" if (a["verified_at_50"] > d["verified_at_50"]
        and a["verified_at_25"] >= d["verified_at_25"]
        and a["strip_toggle_tried_total"] > 0
        and all(o > 40 for r in rows if r["arm"]=="arm" for o in r["strip_toggle_orders"])) else "FALHOU"
    report = {"experiment": "strip-toggle-late-slot-pos40-heldout-r8-r13-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": {"default": d, "arm": a}, "verdict": verdict,
      "limit": "r8-r13 reused + r14 fresh; scheduling calibrated on prior aggregates, "
               "not per-instance labels; family never measured here"}
    out = pathlib.Path(__file__).parent / "results-strip-toggle-late-slot-heldout-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"]), verdict)
if __name__ == "__main__":
    main()
