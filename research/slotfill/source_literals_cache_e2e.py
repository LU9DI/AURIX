"""Cache de _source_literals por fonte (lru limitado, tuplas).

Contexto: apos internar extract_mold, perfil quente plain r14
n=3 budget10 stub+batch25: _recall_values 10,0s cum de 24,1s,
quase tudo _corpus_literal_counters->_source_literals (153
chamadas=51 fontes x3 proposes, ast.parse+2x ast.walk por fonte
por propose). Preparado ja congela contadores; plain re-parseia.
Evolucao: nucleo cacheado por fonte retornando tuplas imutaveis,
wrapper devolve listas novas (isolamento de mutacao identico).
Semantica/ordem/default intactos; oracle intocado.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs referencia pre-mudanca em fontes corpus50+fontes/
testes r14+sinteticas (incl. SyntaxError/docstring/bool/dup),
isolamento de mutacao das listas, contadores corpus iguais
(valor e ordem de itens), igualdade pareada plain vs preparado
r14 n=3 budget10 stub+batch25, microbench mediano 5x
_corpus_literal_counters(corpus50) cache aquecido (declarado;
frio so reportado) ratio <=0,10 vs referencia fresca.
PASSOU iff igualdades E isolamento E wall. Miss=FALHOU.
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
NAME = "source-literals-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.10, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive source-literals equality vs reference AND "
          "mutation isolation AND corpus counters equal (value+"
          "item order) AND r14 paired equality plain vs prepared "
          "AND warmed counters microbench ratio<=0.10",
  "fixed_before_running": "2026-12-14"}
SYNTHETIC = ["", "def broken(:\n", '"""doc"""\nx = "a"\ny = 1\n',
             "x = True\ny = 1.5\nz = 'a'\nw = 'a'\nn = 2\n",
             ("class C:\n    '''d'''\n    def f(self):\n"
              "        'inner doc'\n        return 'v', 3\n"),
             "x = b'bytes'\ny = None\nz = -4\n"]


def _reference_literals(source):
    """Pre-change _source_literals, verbatim semantics."""
    strings, numbers = [], []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return strings, numbers
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    constants = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and id(node) not in docstrings
    ]
    for node in sorted(constants, key=lambda n: (n.lineno, n.col_offset)):
        if isinstance(node.value, str):
            strings.append(repr(node.value))
        elif isinstance(node.value, (int, float)) and not isinstance(
            node.value, bool
        ):
            numbers.append(repr(node.value))
    return strings, numbers


def _reference_counters(corpus):
    strings, numbers = Counter(), Counter()
    for source in corpus:
        s, n = _reference_literals(source)
        strings.update(s)
        numbers.update(n)
    return strings, numbers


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
    sources = (list(corpus)
               + [i.source for i in instances]
               + [i.test_source for i in instances] + SYNTHETIC)
    mismatches = isolation_failures = 0
    for source in sources:
        got = sf._source_literals(source)
        if got != _reference_literals(source):
            mismatches += 1
        got[0].append("'mutated'")
        got[1].append("999")
        if sf._source_literals(source) != _reference_literals(source):
            isolation_failures += 1
    ref_counters = _reference_counters(corpus)
    got_counters = sf._corpus_literal_counters(corpus)
    counters_equal = (
        got_counters == ref_counters
        and [list(c.items()) for c in got_counters]
        == [list(c.items()) for c in ref_counters])

    def bench(fn, clear=None):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            if clear is not None:
                clear()
            start = time.perf_counter()
            total = fn()
            walls.append(time.perf_counter() - start)
            assert total > 0
        return statistics.median(walls)

    def pool(fn):
        s, n = fn(corpus)
        return sum(s.values()) + sum(n.values())

    median_ref = bench(lambda: pool(_reference_counters))
    pool(sf._corpus_literal_counters)  # warm, declared
    median_new = bench(lambda: pool(sf._corpus_literal_counters))
    clear = getattr(getattr(sf, "_source_literals_cached", None),
                    "cache_clear", None)
    median_cold = (bench(lambda: pool(sf._corpus_literal_counters),
                         clear=clear) if clear else median_new)
    ratio = median_new / median_ref
    ratio_cold = median_cold / median_ref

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
              "mutation_isolation": isolation_failures == 0,
              "counters_equal": counters_equal,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.10}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"sources": len(sources), "corpus_sources": len(corpus),
               "mismatches": mismatches,
               "isolation_failures": isolation_failures,
               "median_reference_s": round(median_ref, 4),
               "median_new_s": round(median_new, 4),
               "ratio": round(ratio, 3),
               "median_cold_s": round(median_cold, 4),
               "ratio_cold": round(ratio_cold, 3),
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva fontes corpus50+r14+sinteticas, "
               "isolamento, contadores + pareada r14 n=3 budget10; "
               "microbench cache aquecido declarado, frio so "
               "reportado; pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
