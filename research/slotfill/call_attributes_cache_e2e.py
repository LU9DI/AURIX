"""Cache de atributos de chamada por mold composto.

Contexto: perfil quente plain r14 n=3 budget10 stub+batch25
(2026-12-14): re.findall 20904 chamadas/3 proposes, em grande
parte o filtro aditivo do loop de composicao recomputando
set(findall(shape)) por (base, fragmento) mesmo com moldes
compostos internados repetindo entre linhas/instancias.
Evolucao: Mold.call_attributes cached_property (frozenset,
derivado por parts via lru) substituindo join+regex+set no
filtro; semantica/ordem/default intactos; quirk/oracle
intocados.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs referencia pre-mudanca (set de atributos) em
moldes corpus50, compostos bases top32 x doadores x internal,
moldes das linhas r14, sinteticos (vazio, sem chamada, espacos
antes do parenteses, duplicados), isolamento (frozenset
imutavel, instancia fresca mesmos parts igual), pareada plain
vs preparado r14 n=3 budget10 stub+batch25, microbench mediano
5x sobre compostos cache aquecido (declarado; frio c/ cache
limpo e moldes frescos so reportado) ratio <=0,10 vs referencia.
PASSOU iff igualdades E isolamento E wall. Miss=FALHOU.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "call-attributes-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.10, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive call-attributes equality vs reference AND "
          "isolation AND r14 paired equality plain vs prepared "
          "AND warmed microbench ratio<=0.10",
  "fixed_before_running": "2026-12-14"}
SYNTHETIC_PARTS = [(), ("",), ("{name}",),
                   ("{name}.strip ( ).lower()",),
                   ("{name}.a().b( {name} ).a()",),
                   ("return {name} + {number}",),
                   ("{name}.__init__()",), ("x.y",)]


def _reference(mold):
    """Pre-change additive-filter attribute set, verbatim."""
    shape = "".join(mold.parts)
    return set(re.findall(r"\.([A-Za-z_]\w*)\s*\(", shape))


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
    molds, _freq = sf._molds_and_frequencies(corpus)
    donors = tuple(
        [f for f in prepared.fragments if f.kind == "binary_operator"]
        + [f for f in prepared.fragments
           if f.kind == "attribute_call"][:64])
    composed = []
    for base in molds[:32]:
        for internal in (False, True):
            composed += [m for m, _f in
                         sf._compose_molds(base, donors,
                                           internal=internal)]
    line_molds = [m for inst in instances
                  for line in inst.source.splitlines()
                  if (m := sf.extract_mold(line)) is not None]
    synthetic = [sf.Mold(parts=p, slot_types=tuple(
        x[1:-1] for x in p if x in sf._SLOT_PARTS))
        for p in SYNTHETIC_PARTS]
    groups = {"corpus": molds, "composed": composed,
              "r14_lines": line_molds, "synthetic": synthetic}
    mismatches = isolation_failures = 0
    for group in groups.values():
        for mold in group:
            ref = _reference(mold)
            got = mold.call_attributes
            if got != ref or not isinstance(got, frozenset):
                mismatches += 1
            fresh = sf.Mold(parts=mold.parts,
                            slot_types=mold.slot_types)
            if fresh.call_attributes != ref:
                isolation_failures += 1

    def bench(fn):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            start = time.perf_counter()
            result = fn()
            walls.append(time.perf_counter() - start)
            assert result > 0
        return statistics.median(walls)

    bench_molds = composed * 4
    median_ref = bench(lambda: sum(len(_reference(m))
                                   for m in bench_molds))
    for mold in composed:  # warm, declared
        mold.call_attributes
    median_new = bench(lambda: sum(len(m.call_attributes)
                                   for m in bench_molds))
    clear = getattr(sf, "_call_attributes_for_parts", None)
    if clear is not None:
        clear.cache_clear()
    cold_molds = [sf.Mold(parts=m.parts, slot_types=m.slot_types)
                  for m in bench_molds]
    start = time.perf_counter()
    sum(len(m.call_attributes) for m in cold_molds)
    median_cold = time.perf_counter() - start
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
    summary = {"groups": {k: len(v) for k, v in groups.items()},
               "mismatches": mismatches,
               "isolation_failures": isolation_failures,
               "median_reference_s": round(median_ref, 4),
               "median_new_s": round(median_new, 4),
               "ratio": round(ratio, 3),
               "cold_s": round(median_cold, 4),
               "ratio_cold": round(ratio_cold, 3),
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva corpus50+compostos top32+r14+"
               "sinteticos, isolamento + pareada r14 n=3 budget10; "
               "microbench cache aquecido declarado, frio so "
               "reportado; pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
