"""Cache de moldes/frequencias por fonte (lru, tuplas imutaveis).

Contexto: apos cache _source_literals, perfil quente plain r14
n=3 budget10 stub+batch25 (10,6s): _molds_and_frequencies 0,80s
cum revarrendo ~10k linhas do corpus50 por propose (splitlines+
extract_mold internado+Counter), embora preparado ja congele.
Evolucao: nucleo cacheado por fonte (mold,count) em ordem
first-seen da fonte; merge preserva ordem global/contagens,
wrapper devolve list/Counter novos (isolamento identico).
Semantica/ordem/default intactos; oracle/composition intocados.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs referencia pre-mudanca (lista ordem+Counter valor+
ordem de itens) em corpus50, fontes/testes r14 (juntos e
isolados) e sinteticas (vazia/dup/sem molde), extract_molds
igual, isolamento de mutacao, pareada plain vs preparado r14
n=3 budget10 stub+batch25, microbench mediano 5x
_molds_and_frequencies(corpus50) cache aquecido (declarado;
frio so reportado) ratio <=0,10 vs referencia fresca.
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
NAME = "source-molds-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.10, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive molds+frequencies equality (order+value+"
          "item order) vs reference AND extract_molds equal AND "
          "mutation isolation AND r14 paired equality plain vs "
          "prepared AND warmed microbench ratio<=0.10",
  "fixed_before_running": "2026-12-14"}
SYNTHETIC = ["", "\n\n# so comentario\n", "x = 1\nx = 1\ny = x + 1\n",
             "def f(a):\n    return a + 1\n    return a + 1\n",
             "import os\nclass C:\n    pass\n"]


def _reference(sources, extract_mold):
    """Pre-change _molds_and_frequencies, verbatim semantics."""
    seen, frequencies = {}, Counter()
    for source in sources:
        for line in source.splitlines():
            mold = extract_mold(line)
            if mold is not None:
                seen.setdefault(mold)
                frequencies[mold] += 1
    return list(seen), frequencies


def _equal(got, ref):
    return (got[0] == ref[0] and got[1] == ref[1]
            and list(got[1].items()) == list(ref[1].items()))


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
    groups = [list(corpus), SYNTHETIC,
              [i.source for i in instances],
              [i.test_source for i in instances]]
    groups += [[s] for g in groups[:1] + groups[2:] for s in g]
    groups += [[s] for s in SYNTHETIC]
    mismatches = isolation_failures = 0
    for group in groups:
        ref = _reference(group, sf.extract_mold)
        got = sf._molds_and_frequencies(group)
        if not _equal(got, ref) or sf.extract_molds(group) != ref[0]:
            mismatches += 1
        if got[0]:
            got[0].append(got[0][0])
            got[1][got[0][0]] += 999
            if not _equal(sf._molds_and_frequencies(group), ref):
                isolation_failures += 1

    def bench(fn, clear=None):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            if clear is not None:
                clear()
            start = time.perf_counter()
            molds, freq = fn()
            walls.append(time.perf_counter() - start)
            assert len(molds) > 0 and sum(freq.values()) > 0
        return statistics.median(walls)

    median_ref = bench(lambda: _reference(corpus, sf.extract_mold))
    sf._molds_and_frequencies(corpus)  # warm, declared
    median_new = bench(lambda: sf._molds_and_frequencies(corpus))
    clear = getattr(getattr(sf, "_source_molds_cached", None),
                    "cache_clear", None)
    median_cold = (bench(lambda: sf._molds_and_frequencies(corpus),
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
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.10}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"groups": len(groups), "corpus_sources": len(corpus),
               "molds": len(prepared.molds),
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
