"""Corpus preparado reutilizavel (consolidacao API + custo), r8-r14.

Eixo fora de toggle/preset/similaridade: propose_slotfill_repair
recomputa molds/frequencias/IDF/fragmentos do corpus50 a cada
instancia (~1,2s CPU medido: molds 0,31 + freq 0,68 + fragmentos
0,21). prepare_slotfill_corpus(corpus) congela isso uma vez
(PreparedSlotfillCorpus imutavel, fingerprint SHA-256) e propose
aceita o objeto no lugar da lista; reuso entre instancias nao muta
o preparado. Default (lista) intacto, mesma ordem/cobertura.
Ambos os bracos com stub+batch25 explicitos (custo ja aprovado nos
ciclos anteriores) para isolar o prep; sem preset.

Gate fixado ANTES de implementar/rodar (2026-12-14): bracos plain
(lista) vs prepared (objeto preparado 1x no pai), pool r8-r14 n=13,
budget50, Pool(4) intercalado. PASSOU iff igualdade pareada total
(verified, oracle_calls, execucoes, launches, rendered_seq) E
verified@50==4 nos dois (ancora) E calls 577 e launches 25 nos dois
E fingerprint registrado == fingerprint do pai em todo prepared E
wall mediano prepared <=0.95*plain. Miss=FALHOU; opt-in.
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
NAME = "prepared-corpus-heldout"
FLAGS = {"experimental_oracle_pytest_stub": True,
         "experimental_oracle_batch": True, "oracle_batch_size": 25}
THRESHOLDS = {"budget": BUDGET, "arms": ["plain", "prepared"],
  "pool": "heldout r8-r13 n=10 + fresh r14 n=3", "flags_both_arms": FLAGS,
  "gate": "paired equality all AND verified@50==4 both AND calls577 "
          "launches25 both AND fingerprint matches AND median wall "
          "prepared<=0.95*plain",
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


def _corpus():
    from aurix.evaluation.slotfill import corpus_from_workspace
    root = pathlib.Path(__file__).resolve().parents[2]
    return corpus_from_workspace(root, limit=50, exclude=[
        "aurix/evaluation/slotfill.py", "aurix/evaluation/experimental_rerank.py"])


def _run(job):
    instance, arm, payload = job
    from aurix.evaluation.slotfill import propose_slotfill_repair
    t = time.perf_counter()
    r = propose_slotfill_repair(instance, payload, confirm=True,
        max_candidates=BUDGET, **FLAGS)
    return {"instance_id": instance.instance_id, "arm": arm,
      "verified": r["status"] == "verified_proposal", "status": r["status"],
      "oracle_calls": r["candidates_tried"],
      "executions": r.get("oracle_test_executions", 0),
      "launches": r.get("oracle_subprocess_launches", 0),
      "corpus_prepared": r.get("corpus_prepared"),
      "corpus_fingerprint": r.get("corpus_fingerprint"),
      "rendered_seq": [c["rendered"] for c in r["candidate_records"]],
      "wall_seconds": round(time.perf_counter() - t, 3)}


def main():
    from aurix.evaluation.slotfill import prepare_slotfill_corpus
    corpus = _corpus()
    prep_times = []
    prepared = None
    for _ in range(5):
        t = time.perf_counter()
        prepared = prepare_slotfill_corpus(corpus)
        prep_times.append(round(time.perf_counter() - t, 3))
    jobs = []
    for i, inst in enumerate(_pool()):
        arms = [("plain", corpus), ("prepared", prepared)]
        jobs += [(inst, a, p) for a, p in arms[i % 2:] + arms[:i % 2]]
    ckpt = pathlib.Path(__file__).parent / f".{NAME}-checkpoint.jsonl"
    done = {}
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[(r["instance_id"], r["arm"])] = r
    todo = [j for j in jobs if (j[0].instance_id, j[1]) not in done]
    print(f"resume: {len(done)} done, {len(todo)} todo, "
          f"prepare median {statistics.median(prep_times)}s", flush=True)
    with multiprocessing.get_context("fork").Pool(4) as w, \
            ckpt.open("a", encoding="utf-8") as fh:
        for row in w.imap_unordered(_run, todo):
            done[(row["instance_id"], row["arm"])] = row
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print("done", row["instance_id"], row["arm"], row["verified"],
                  row["oracle_calls"], row["wall_seconds"], len(done),
                  flush=True)
    rows = [done[(j[0].instance_id, j[1])] for j in jobs]

    def summ(arm):
        rs = [r for r in rows if r["arm"] == arm]
        return {"n": len(rs), "verified_at_50": sum(r["verified"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "total_launches": sum(r["launches"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs),
          "total_wall_seconds": round(sum(r["wall_seconds"] for r in rs), 3)}
    s = {a: summ(a) for a in ("plain", "prepared")}
    s["prepare_median_seconds"] = statistics.median(prep_times)
    s["prepare_times_seconds"] = prep_times
    s["fingerprint"] = prepared.fingerprint
    s["molds"] = len(prepared.molds)
    s["fragments"] = len(prepared.fragments)
    by = {(r["instance_id"], r["arm"]): r for r in rows}
    ids = [j[0].instance_id for j in jobs[::2]]
    checks = {
      "paired_equal": all(by[(i, "prepared")][k] == by[(i, "plain")][k]
          for i in ids for k in ("verified", "oracle_calls", "executions",
                                 "launches", "rendered_seq")),
      "anchor4": all(s[a]["verified_at_50"] == 4
                     for a in ("plain", "prepared")),
      "calls577_launches25": all(
          s[a]["total_oracle_calls"] == 577 and s[a]["total_launches"] == 25
          for a in ("plain", "prepared")),
      "fingerprint_recorded": all(
          by[(i, "prepared")]["corpus_prepared"] is True
          and by[(i, "prepared")]["corpus_fingerprint"]
          == prepared.fingerprint
          and by[(i, "plain")]["corpus_prepared"] is False for i in ids),
      "wall_median_ratio_le_0.95":
          s["prepared"]["median_wall_seconds"]
          <= 0.95 * s["plain"]["median_wall_seconds"]}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": f"{NAME}-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": s, "checks": checks, "verdict": verdict,
      "limit": "pool reutilizado (saturado); preparado e cache exato do "
               "prep, igualdade esperada por construcao, ancora guarda "
               "regressao; pickle do preparado fora do wall do worker; "
               "wall sob Pool(4) com contencao"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(s), checks, verdict)


if __name__ == "__main__":
    main()
