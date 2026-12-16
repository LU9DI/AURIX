"""Cache de extract_fragments por (moldes, frequencias).

Contexto: perfil quente plain r14 n=3 budget10 stub+batch25
(2026-12-14): extract_fragments 0,75s cum/3 proposes revarrendo
2859 moldes corpus50 (regex+paren scan) por propose, apos caches
de moldes/literais. Funcao pura de (moldes, frequencias).
Evolucao: lru 16 por (tupla de moldes, tupla de itens de
frequencias ou None), tupla interna de Fragment frozen nunca
exposta, wrapper devolve lista nova. Semantica/ordem/default
intactos; quirk/oracle intocados.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs referencia pre-mudanca (lista completa, ordem
incluida) em corpus50, fontes/testes r14, sinteticas, vazio,
duplicados, frequencias None/reordenadas/subconjunto, isolamento
de mutacao, pareada plain vs preparado r14 n=3 budget10
stub+batch25, microbench mediano 5x extract_fragments corpus50
cache aquecido (declarado; frio c/ cache limpo so reportado)
ratio <=0,10 vs referencia fresca.
PASSOU iff igualdades E isolamento E wall. Miss=FALHOU.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "fragments-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.10, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive fragments equality (full ordered list) vs "
          "reference AND mutation isolation AND r14 paired "
          "equality plain vs prepared AND warmed microbench "
          "ratio<=0.10",
  "fixed_before_running": "2026-12-14"}
SYNTHETIC = ["", "x = a.lower().strip()\n",
             "def f(a):\n    return a.replace('x', 'y') + b.name\n",
             "y = a + b - c * d\nz = obj.attr.method(1, (2 + 3))\n"]


def _reference(molds, frequencies, sf):
    """Pre-change extract_fragments, verbatim semantics."""
    counts = Counter()
    for mold in molds:
        shape = "".join(mold.parts)
        weight = frequencies[mold] if frequencies is not None else 1
        for match in sf._FRAGMENT_CALL_RE.finditer(shape):
            depth = 0
            end = None
            for index in range(match.end() - 1, len(shape)):
                if shape[index] == "(":
                    depth += 1
                elif shape[index] == ")":
                    depth -= 1
                    if depth == 0:
                        end = index + 1
                        break
            if end is None:
                continue
            fragment = shape[match.start():end]
            if len(fragment) <= 48 and fragment.count("{") <= 2:
                counts[(fragment, "attribute_call",
                        match.group(1))] += weight
        for match in sf._FRAGMENT_BINOP_RE.finditer(shape):
            fragment = f" {match.group(1)} {match.group(2)}"
            counts[(fragment, "binary_operator", None)] += weight
        for match in sf._FRAGMENT_ATTR_RE.finditer(shape):
            counts[(f".{match.group(1)}", "attribute_access",
                    match.group(1))] += weight
    return [
        sf.Fragment(shape=shape, kind=kind, attribute=attribute,
                    frequency=count)
        for (shape, kind, attribute), count in sorted(
            counts.items(), key=lambda item: (-item[1], item[0][0]))
    ]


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
    groups = []
    for sources in (corpus, SYNTHETIC,
                    [i.source for i in instances],
                    [i.test_source for i in instances]):
        molds, freq = sf._molds_and_frequencies(sources)
        groups += [(molds, freq), (molds, None),
                   (molds, Counter(dict(reversed(list(freq.items()))))),
                   (molds[:37], Counter({m: freq[m]
                                          for m in molds[:37]})),
                   (molds[:5] + molds[:5],
                    Counter({m: freq[m] for m in molds[:5]}))]
    groups += [([], Counter()), ([], None)]
    mismatches = isolation_failures = 0
    for molds, freq in groups:
        ref = _reference(molds, freq, sf)
        got = sf.extract_fragments(molds, freq)
        if got != ref:
            mismatches += 1
        if got:
            got.append(got[0])
            got.pop(0)
            if sf.extract_fragments(molds, freq) != ref:
                isolation_failures += 1

    molds, freq = sf._molds_and_frequencies(corpus)

    def bench(fn, clear=None):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            if clear is not None:
                clear()
            start = time.perf_counter()
            result = fn()
            walls.append(time.perf_counter() - start)
            assert len(result) > 0
        return statistics.median(walls)

    median_ref = bench(lambda: _reference(molds, freq, sf))
    sf.extract_fragments(molds, freq)  # warm, declared
    median_new = bench(lambda: sf.extract_fragments(molds, freq))

    def clear():
        fn = getattr(sf, "_extract_fragments_cached", None)
        if fn is not None:
            fn.cache_clear()
    median_cold = bench(lambda: sf.extract_fragments(molds, freq),
                        clear=clear)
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
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.10}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"groups": len(groups), "molds": len(molds),
               "fragments": len(prepared.fragments),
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
      "limit": "igualdade exaustiva corpus50+r14+sinteticas, "
               "isolamento + pareada r14 n=3 budget10; microbench "
               "cache aquecido declarado, frio so reportado; "
               "pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
