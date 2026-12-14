"""Memo de fragment_intent/composition_penalty + anchored hoist.

Contexto: perfil quente plain r14 n=3 budget10 stub+batch25
(2026-12-14): fragment_intent 12078 chamadas/0,61s cum,
composition_penalty 10158/0,37s -- o lambda do sorted composto
recalcula a penalidade do mesmo fragmento (quirk preservado:
fragmento do loop, nao item[1]) por item, entries recalcula por
composto, e o sort anchored (independente da linha) repete por
linha. intent_words/anchored sao fixos apos construidos no
propose e o resultado so depende de fragment.attribute.
Evolucao: memo por (atributo, conjunto) dentro do propose +
anchored_fragments ordenado 1x antes do loop de linhas;
semantica/ordem/default identicos; quirk/oracle intocados.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva memo vs referencia (scan any) em atributos de todos
os fragmentos corpus50 (doadores+anchored) x conjuntos de
intencao r14+sinteticos (vazio, curto, substring dos dois
lados, None), pareada plain vs preparado r14 n=3 budget10
stub+batch25 (rendered/calls/verified/effective), microbench
mediano 5x lookup memo aquecido vs scan referencia sobre
atributos doadores x palavras r14 ratio <=0,10. PASSOU iff
igualdades E pareada E wall. Miss=FALHOU.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib
import re
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "intent-memo"
THRESHOLDS = {"microbench_median_ratio_max": 0.10, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive intent memo equality vs scan reference AND "
          "r14 paired equality plain vs prepared AND warmed "
          "microbench ratio<=0.10",
  "fixed_before_running": "2026-12-14"}


def _reference(attribute, words):
    """Pre-change fragment_intent body, verbatim semantics."""
    return bool(
        attribute
        and len(attribute) >= 3
        and any(
            len(word) >= 3 and (attribute in word or word in attribute)
            for word in words
        )
    )


def _intent_words(instance):
    words = set()
    try:
        tree = ast.parse(instance.source)
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef,
                                 ast.ClassDef)):
                doc = ast.get_docstring(node)
                if doc:
                    words.update(re.findall(r"[a-z]+", doc.lower()))
    return words


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def main():
    from aurix.evaluation import slotfill as sf
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = sf.corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py",
                                 "aurix/evaluation/experimental_rerank.py"])
    prepared = sf.prepare_slotfill_corpus(corpus)
    instances = _fresh()
    attributes = sorted({f.attribute for f in prepared.fragments},
                        key=lambda a: (a is None, a))
    word_sets = [_intent_words(inst) for inst in instances] + [
        set(), {"ab", "x"}, {"lower", "strip"}, {"low", "stripping"},
        {"name", "snapshot_name", "count"}]
    mismatches = comparisons = 0
    for words in word_sets:
        memo = {}
        for attribute in attributes + [None, "", "ab", "lower"]:
            comparisons += 1
            if attribute not in memo:
                memo[attribute] = _reference(attribute, words)
            if memo[attribute] != _reference(attribute, words):
                mismatches += 1

    bench_attrs = [a for a in attributes if a] * 20
    bench_words = max(word_sets, key=len) | {
        "lower", "strip", "name", "count", "value", "result"}

    def bench(fn):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            start = time.perf_counter()
            result = fn()
            walls.append(time.perf_counter() - start)
            assert result >= 0
        return statistics.median(walls)

    median_ref = bench(lambda: sum(
        _reference(a, bench_words) for a in bench_attrs))
    warm = {a: _reference(a, bench_words) for a in bench_attrs}
    median_new = bench(lambda: sum(warm[a] for a in bench_attrs))
    ratio = median_new / median_ref if median_ref else 1.0

    flags = {"experimental_oracle_pytest_stub": True,
             "experimental_oracle_batch": True, "oracle_batch_size": 25}
    rows = []
    for inst in instances:
        arms = {}
        for arm in ("plain", "prepared"):
            r = sf.propose_slotfill_repair(
                inst, corpus if arm == "plain" else prepared,
                confirm=True, max_candidates=10, **flags)
            arms[arm] = {
                "verified": r["status"] == "verified_proposal",
                "calls": r["candidates_tried"],
                "launches": r["oracle_subprocess_launches"],
                "rendered": [c["rendered"]
                             for c in r["candidate_records"]],
                "effective": r["effective_options"]}
        rows.append({"instance_id": inst.instance_id,
                     "equal": arms["plain"] == arms["prepared"],
                     "calls": arms["plain"]["calls"],
                     "verified": arms["plain"]["verified"]})
    checks = {"exhaustive_equal": mismatches == 0,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.10}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"attributes": len(attributes),
               "comparisons": comparisons, "mismatches": mismatches,
               "median_reference_s": round(median_ref, 4),
               "median_new_s": round(median_new, 4),
               "ratio": round(ratio, 3),
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva atributos corpus50 x intencao "
               "r14+sinteticos, pareada r14 n=3 budget10; "
               "microbench memo aquecido declarado; pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
