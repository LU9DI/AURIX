"""Internacao de molds compostos (custo rank/distancia).

Perfil (r14 budget10, pos lazy/type-implausible): rank_key
28105 chamadas, _structural_distance 23174, typed_tokens
10364/_typed_tokens 66255 -- molds compostos nascem novos via
_mold_from_shape por linha/instancia (20822 chamadas), entao os
cached_property (typed_tokens/literal_tokens/mascaras) recomputam
para a mesma shape repetida. Evolucao: lru_cache em
_mold_from_shape (Mold frozen/hashable por valor; identidade
reutilizada so preserva os caches derivados, semantica igual).
Default intacto.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs construcao fresca de referencia (parts/slot_types/
typed_tokens/literal_tokens/distancia p/ linhas r14) em shapes
corpus50 + compostas reais (_compose_molds top32 x fragmentos
doadores) + sinteticas, identidade na 2a chamada, igualdade
pareada plain vs preparado r14 n=3 budget10 stub+batch25,
microbench mediano 5x construir+typed+literal pool (cache
aquecido, declarado) ratio <=0,20 vs fresco; frio so reportado.
PASSOU iff igualdade exaustiva E identidade E pareada E wall.
Miss=FALHOU.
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
NAME = "mold-interning"
THRESHOLDS = {"microbench_median_ratio_max": 0.20, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive equality vs fresh construction AND identity "
          "AND r14 paired equality plain vs prepared AND warmed "
          "microbench ratio<=0.20",
  "fixed_before_running": "2026-12-14"}

SYNTHETIC = [
    "return {name}.strip()",
    "return {name} + {number}",
    "{name} = {string}",
    "if {name} < {number}:",
    "return {name}",
    "{number}",
    "pass",
    "",
]


def _fresh_mold(shape: str):
    from aurix.evaluation.slotfill import Mold
    parts = tuple(re.split(r"(\{(?:name|number|string)\})", shape))
    slot_types = tuple(p[1:-1] for p in parts
                       if p in ("{name}", "{number}", "{string}"))
    return Mold(parts=parts, slot_types=slot_types)


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def main():
    from aurix.evaluation.slotfill import (
        _compose_molds, _mold_from_shape, _structural_distance,
        _typed_tokens, corpus_from_workspace, extract_fragments,
        prepare_slotfill_corpus, propose_slotfill_repair)
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py",
                                 "aurix/evaluation/experimental_rerank.py"])
    prepared = prepare_slotfill_corpus(corpus)
    instances = _fresh()
    fragments = [f for f in extract_fragments(
        list(prepared.molds),
        {m: c for m, c in prepared.frequencies})
        if f.kind in ("binary_operator", "attribute_call")]
    shapes = {"".join(m.parts) for m in prepared.molds}
    for base in prepared.molds[:32]:
        for mold, _frag in _compose_molds(base, fragments):
            shapes.add("".join(mold.parts))
    pool = sorted(shapes) + SYNTHETIC
    targets = [_typed_tokens(line.strip())
               for inst in instances
               for line in inst.source.splitlines() if line.strip()]
    mismatches = 0
    identity_failures = 0
    for shape in pool:
        got = _mold_from_shape(shape)
        if _mold_from_shape(shape) is not got:
            identity_failures += 1
        ref = _fresh_mold(shape)
        if (got.parts != ref.parts or got.slot_types != ref.slot_types
                or got.typed_tokens != ref.typed_tokens
                or got.literal_tokens != ref.literal_tokens
                or any(_structural_distance(got, t)
                       != _structural_distance(ref, t) for t in targets)):
            mismatches += 1

    def bench(fn, clear=None):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            if clear is not None:
                clear()
            start = time.perf_counter()
            total = 0
            for shape in pool:
                mold = fn(shape)
                total += len(mold.typed_tokens) + len(mold.literal_tokens)
            walls.append(time.perf_counter() - start)
            assert total > 0
        return statistics.median(walls)

    median_fresh = bench(_fresh_mold)
    median_warm = bench(_mold_from_shape)
    clear = getattr(_mold_from_shape, "cache_clear", None)
    median_cold = bench(_mold_from_shape, clear=clear) if clear else None
    ratio = median_warm / median_fresh
    ratio_cold = median_cold / median_fresh if median_cold else None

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
    checks = {"exhaustive_equal": mismatches == 0,
              "identity": identity_failures == 0,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.20}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"pool": len(pool), "targets": len(targets),
               "mismatches": mismatches,
               "identity_failures": identity_failures,
               "median_fresh_s": round(median_fresh, 4),
               "median_warm_s": round(median_warm, 4),
               "ratio_warm": round(ratio, 3),
               "median_cold_s": round(median_cold, 4) if median_cold else None,
               "ratio_cold": round(ratio_cold, 3) if ratio_cold else None,
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva shapes corpus50+compostas top32"
               "+sinteticas x linhas r14 + pareada r14 n=3 "
               "budget10; microbench cache aquecido declarado, "
               "frio so reportado; pool contaminado declarado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
