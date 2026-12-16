"""Instanciacoes preguicosas por stream (custo geracao).

Perfil (r14 budget10, pos ciclos recall/distancia): streams
materializam ate 64 combos por mold (384 molds, 0,38s) antes de
qualquer oracle, embora o budget consuma poucos combos por
stream. Evolucao: _LazyInstantiations com __len__/__getitem__
(mesma ordem itertools.product, decomposicao mixed-radix,
cache por indice); stream/push/heap intactos. Default intacto.

Gate fixado ANTES de implementar/rodar (2026-12-14): list(lazy)
== _instantiations exaustivo em todos os molds corpus50 com
values r14 + sinteticos (pool vazio, 1 slot, limite), igualdade
pareada plain vs preparado r14 n=3 budget10 stub+batch25
(verified/calls/launches/rendered/effective), microbench
mediano 5x construir+primeiro item ratio <=0,20 vs materializar.
PASSOU iff igualdade exaustiva E pareada E wall. Miss=FALHOU.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "lazy-instantiations"
THRESHOLDS = {"microbench_median_ratio_max": 0.20, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive lazy==materialised AND r14 paired equality "
          "plain vs prepared AND microbench ratio<=0.20",
  "fixed_before_running": "2026-12-14"}


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def main():
    from aurix.evaluation.slotfill import (
        _LazyInstantiations, _instantiations, _recall_values,
        corpus_from_workspace, prepare_slotfill_corpus,
        propose_slotfill_repair)
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py",
                                 "aurix/evaluation/experimental_rerank.py"])
    prepared = prepare_slotfill_corpus(corpus)
    instances = _fresh()
    value_sets = [_recall_values(inst.source, corpus, inst.test_source)
                  for inst in instances]
    value_sets.append({"name": ["a"], "string": [], "number": ["1"]})
    value_sets.append({"name": ["a", "b"], "string": ["'x'"],
                       "number": ["1", "2", "3"]})
    mismatches = 0
    compared = 0
    for values in value_sets:
        for mold in prepared.molds:
            lazy = _LazyInstantiations(mold, values)
            materialised = _instantiations(mold, values)
            compared += 1
            if len(lazy) != len(materialised) or list(lazy) != materialised:
                mismatches += 1
    values = value_sets[0]
    walls = {"materialised": [], "lazy": []}
    for rep in range(THRESHOLDS["reps"]):
        order = ("materialised", "lazy") if rep % 2 == 0 else (
            "lazy", "materialised")
        for arm in order:
            start = time.perf_counter()
            if arm == "materialised":
                total = sum(len(_instantiations(m, values))
                            for m in prepared.molds)
            else:
                total = 0
                for mold in prepared.molds:
                    lazy = _LazyInstantiations(mold, values)
                    total += len(lazy)
                    if len(lazy):
                        total += len(lazy[0]) > 0
            walls[arm].append(time.perf_counter() - start)
            assert total > 0
    median_mat = statistics.median(walls["materialised"])
    median_lazy = statistics.median(walls["lazy"])
    ratio = median_lazy / median_mat
    flags = {"experimental_oracle_pytest_stub": True,
             "experimental_oracle_batch": True, "oracle_batch_size": 25}
    rows = []
    for inst in instances:
        arms = {}
        for arm in ("plain", "prepared"):
            r = propose_slotfill_repair(
                inst, corpus if arm == "plain" else prepared,
                confirm=True, max_candidates=10, **flags)
            arms[arm] = {
                "verified": r["status"] == "verified_proposal",
                "calls": r["candidates_tried"],
                "launches": r["oracle_subprocess_launches"],
                "rendered": [c["rendered"] for c in r["candidate_records"]],
                "effective": r["effective_options"]}
        rows.append({"instance_id": inst.instance_id,
                     "equal": arms["plain"] == arms["prepared"],
                     "calls": arms["plain"]["calls"],
                     "verified": arms["plain"]["verified"]})
    checks = {"lazy_equal": mismatches == 0,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.20}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"molds": len(prepared.molds), "compared": compared,
               "mismatches": mismatches,
               "median_materialised_s": round(median_mat, 3),
               "median_lazy_s": round(median_lazy, 3),
               "ratio": round(ratio, 3),
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva corpus50 x values r14/sinteticos "
               "+ pareada r14 n=3 budget10; pool contaminado declarado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
