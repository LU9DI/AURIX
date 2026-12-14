"""Cache de _compose_molds (custo composicao por linha).

Perfil (r14 budget10): _compose_molds 259 chamadas, 185 unicas
(base, fragmentos doadores, internal) -- 29% repetidas entre
linhas/instancias, cada uma refazendo join da shape, regex de
posicoes e varredura dos 77 fragmentos doadores. Evolucao:
helper com lru_cache devolvendo tupla imutavel de pares
(mold internado, fragmento); _compose_molds devolve lista nova
a cada chamada. Semantica/ordem/default intactos.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs referencia pre-mudanca (ordem e fragmentos) em
bases corpus50 top32 + molds das linhas r14 x internal
False/True x fragmentos doadores do propose, lista devolvida
independente entre chamadas, igualdade pareada plain vs
preparado r14 n=3 budget10 stub+batch25, microbench mediano 5x
bases top64 (cache aquecido, declarado; frio so reportado)
ratio <=0,35 vs referencia. PASSOU iff igualdades E wall.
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
NAME = "compose-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.35, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive compose equality vs reference AND "
          "independent returned list AND r14 paired equality "
          "plain vs prepared AND warmed microbench ratio<=0.35",
  "fixed_before_running": "2026-12-14"}


def _reference_compose(base, fragments, *, internal=False):
    """Pre-change _compose_molds, verbatim semantics."""
    from aurix.evaluation.slotfill import _mold_from_shape
    shape = "".join(base.parts)
    chain_positions = [
        match.start() for match in re.finditer(r"\.[A-Za-z_]\w*\(", shape)
    ]
    internal_positions = [
        match.end()
        for match in re.finditer(r"\{name\}", shape)
        if match.end() < len(shape)
        and re.match(
            r"\s+(?:in|is|and|or|if|else|for)\b|\s*[,)\]}:]"
            r"|\s*(?:==|!=|<=|>=|<|>|\+|-|\*|/|%|//|\*\*)",
            shape[match.end():],
        )
    ]
    composed = {}
    for fragment in fragments:
        if fragment.kind == "attribute_call":
            if fragment.attribute and f".{fragment.attribute}(" in shape:
                continue
            positions = list(chain_positions) + (
                internal_positions if internal else []
            )
            if shape.endswith((")", "{name}")):
                positions.append(len(shape))
        else:
            positions = (
                [len(shape)] if shape.endswith((")", "{name}", "{number}"))
                else []
            )
        for position in positions:
            candidate = shape[:position] + fragment.shape + shape[position:]
            if candidate != shape:
                composed.setdefault(
                    candidate, (_mold_from_shape(candidate), fragment))
    return list(composed.values())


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
    donor = [f for f in prepared.fragments
             if f.kind == "binary_operator"] + [
        f for f in prepared.fragments
        if f.kind == "attribute_call"][:64]
    bases = list(prepared.molds[:32])
    for inst in instances:
        for line in inst.source.splitlines():
            mold = sf.extract_mold(line)
            if mold is not None and mold not in bases:
                bases.append(mold)
    mismatches = compared = composed_total = 0
    list_independent = True
    for base in bases:
        for internal in (False, True):
            compared += 1
            got = sf._compose_molds(base, donor, internal=internal)
            ref = _reference_compose(base, donor, internal=internal)
            composed_total += len(ref)
            if [(m.parts, f) for m, f in got] != \
                    [(m.parts, f) for m, f in ref]:
                mismatches += 1
            again = sf._compose_molds(base, donor, internal=internal)
            if again is got:
                list_independent = False
            got.append(got[0] if got else None)
            third = sf._compose_molds(base, donor, internal=internal)
            if len(third) != len(ref):
                list_independent = False

    bench_bases = list(prepared.molds[:64])

    def bench(fn, clear=None):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            if clear is not None:
                clear()
            start = time.perf_counter()
            total = sum(len(fn(base, donor)) for base in bench_bases)
            walls.append(time.perf_counter() - start)
            assert total > 0
        return statistics.median(walls)

    median_ref = bench(_reference_compose)
    median_new = bench(sf._compose_molds)
    clear = getattr(getattr(sf, "_compose_molds_cached", None),
                    "cache_clear", None)
    median_cold = bench(sf._compose_molds, clear=clear) if clear else None
    ratio = median_new / median_ref
    ratio_cold = median_cold / median_ref if median_cold else None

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
                "rendered": [c["rendered"] for c in r["candidate_records"]],
                "effective": r["effective_options"]}
        rows.append({"instance_id": inst.instance_id,
                     "equal": arms["plain"] == arms["prepared"],
                     "calls": arms["plain"]["calls"],
                     "verified": arms["plain"]["verified"]})
    checks = {"exhaustive_equal": mismatches == 0,
              "list_independent": list_independent,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.35}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"bases": len(bases), "compared": compared,
               "donor_fragments": len(donor),
               "composed_total": composed_total,
               "mismatches": mismatches,
               "median_reference_s": round(median_ref, 4),
               "median_new_s": round(median_new, 4),
               "ratio": round(ratio, 3),
               "median_cold_s": round(median_cold, 4)
               if median_cold else None,
               "ratio_cold": round(ratio_cold, 3)
               if ratio_cold else None,
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva bases corpus50 top32+linhas "
               "r14 x internal x doadores propose + pareada r14 "
               "n=3 budget10; microbench top64 cache aquecido "
               "declarado, frio so reportado; pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
