"""Contadores de literais do corpus no preparado (custo recall).

Perfil (r14 budget10): _recall_values re-parseia as 50 fontes do
corpus a cada propose (5,4s de 14,4s), mesmo com corpus preparado
-- molds/IDF/fragmentos ja vem congelados, literais nao. Evolucao:
prepare_slotfill_corpus congela contadores string/number do corpus
(mesma extracao AST, docstrings fora); propose com preparado usa
os contadores sem re-parsear; caminho plain intacto.

Gate fixado ANTES de implementar/rodar (2026-12-14): contadores
congelados identicos a referencia AST independente (corpus50),
igualdade pareada plain vs preparado (stub+batch25, budget10)
nas 3 instancias fresh r14 (verified/calls/launches/rendered/
effective), wall mediano preparado <=0,85*plain (ordem alternada).
PASSOU iff contadores E igualdade E wall. Miss=FALHOU; opt-in.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "recall-counters"
THRESHOLDS = {"wall_median_ratio_max": 0.85, "budget": 10, "r14_n": 3,
  "gate": "frozen counters == independent AST reference AND r14 "
          "paired equality plain vs prepared AND wall ratio<=0.85",
  "fixed_before_running": "2026-12-14"}


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def _reference_counters(corpus):
    strings: Counter[str] = Counter()
    numbers: Counter[str] = Counter()
    for source in corpus:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or id(node) in docstrings:
                continue
            if isinstance(node.value, str):
                strings[repr(node.value)] += 1
            elif isinstance(node.value, (int, float)) and not isinstance(
                    node.value, bool):
                numbers[repr(node.value)] += 1
    return strings, numbers


def main():
    from aurix.evaluation.slotfill import (
        corpus_from_workspace, prepare_slotfill_corpus,
        propose_slotfill_repair)
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py",
                                 "aurix/evaluation/experimental_rerank.py"])
    prepared = prepare_slotfill_corpus(corpus)
    ref_strings, ref_numbers = _reference_counters(corpus)
    counters_equal = (
        dict(prepared.corpus_string_literals) == dict(ref_strings)
        and dict(prepared.corpus_number_literals) == dict(ref_numbers))
    flags = {"experimental_oracle_pytest_stub": True,
             "experimental_oracle_batch": True, "oracle_batch_size": 25}
    rows = []
    walls = {"plain": [], "prepared": []}
    for index, inst in enumerate(_fresh()):
        arms = {}
        order = ("plain", "prepared") if index % 2 == 0 else (
            "prepared", "plain")
        for arm in order:
            start = time.perf_counter()
            r = propose_slotfill_repair(
                inst, corpus if arm == "plain" else prepared,
                confirm=True, max_candidates=10, **flags)
            walls[arm].append(time.perf_counter() - start)
            arms[arm] = {
                "verified": r["status"] == "verified_proposal",
                "calls": r["candidates_tried"],
                "launches": r["oracle_subprocess_launches"],
                "rendered": [c["rendered"] for c in r["candidate_records"]],
                "effective": r["effective_options"]}
        rows.append({"instance_id": inst.instance_id, "arms": arms,
                     "equal": arms["plain"] == arms["prepared"]})
    median_plain = statistics.median(walls["plain"])
    median_prepared = statistics.median(walls["prepared"])
    ratio = median_prepared / median_plain
    checks = {"counters_equal": counters_equal,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "wall_ratio": ratio <= THRESHOLDS["wall_median_ratio_max"]}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"string_literals": len(ref_strings),
               "number_literals": len(ref_numbers),
               "r14_n": len(rows),
               "r14_calls": sum(r["arms"]["plain"]["calls"] for r in rows),
               "r14_verified": sum(r["arms"]["plain"]["verified"]
                                   for r in rows),
               "wall_median_plain": round(median_plain, 3),
               "wall_median_prepared": round(median_prepared, 3),
               "wall_ratio": round(ratio, 3)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": [{k: v for k, v in r.items() if k != "arms"} for r in rows],
      "verdict": verdict,
      "limit": "r14 n=3 budget10; pool contaminado declarado, "
               "igualdade pareada e o gate, sem claim de ranking"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
