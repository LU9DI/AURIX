"""Distancia estrutural bit-parallel Myers/Hyyro (re-gate).

FALHOU anterior preservado (cache tokens+DP enxuta ratio 0,871
>0,70, igualdade exaustiva ok): DP celula a celula domina.
Evolucao: Levenshtein bit-parallel com mascaras por mold
(literal por texto, slot por tipo -- mesma semantica de match
do DP), O(|target|) operacoes bigint por par em vez de
O(|mold|*|target|) celulas. Ordem/default identicos se a
distancia for identica; gate prova exaustivamente.

Gate fixado ANTES de implementar/rodar (2026-12-14): distancia
nova == referencia DP antiga em TODOS os pares mold x linha
elegivel r14 (corpus50 preparado, 57180 pares), ordem por
(distancia, parts) identica por linha, microbench mediano 3x
ratio <=0,50. PASSOU iff igualdade E ordem E wall.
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
NAME = "structural-distance-bitparallel"
THRESHOLDS = {"microbench_median_ratio_max": 0.50, "reps": 3,
  "gate": "exhaustive distance equality vs old DP AND per-line "
          "rank order equality AND microbench ratio<=0.50",
  "fixed_before_running": "2026-12-14"}
SLOT_PARTS = {"{name}", "{number}", "{string}"}


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def _reference_distance(mold, target_tokens, typed_tokens):
    mold_tokens = []
    for part in mold.parts:
        if part in SLOT_PARTS:
            mold_tokens.append(("slot", part[1:-1]))
        else:
            mold_tokens.extend(typed_tokens(part))
    previous = list(range(len(target_tokens) + 1))
    for i, (mold_kind, mold_text) in enumerate(mold_tokens, start=1):
        current = [i]
        for j, (target_kind, target_text) in enumerate(
                target_tokens, start=1):
            if mold_kind == "slot":
                substitution = 0 if target_kind == mold_text else 1
            else:
                substitution = 0 if mold_text == target_text else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + substitution))
        previous = current
    return previous[-1]


def main():
    from aurix.evaluation.slotfill import (
        _structural_distance, _typed_tokens, corpus_from_workspace,
        prepare_slotfill_corpus)
    root = pathlib.Path(__file__).resolve().parents[2]
    prepared = prepare_slotfill_corpus(corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py",
                                 "aurix/evaluation/experimental_rerank.py"]))
    lines = []
    for inst in _fresh():
        for line in inst.source.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith(
                    ('"""', "'''", "#", "def ", "class ",
                     "import ", "from ")):
                lines.append(_typed_tokens(stripped))
    pairs = [(mold, tokens) for tokens in lines
             for mold in prepared.molds]
    mismatches = 0
    order_equal = True
    for tokens in lines:
        reference = sorted(
            prepared.molds,
            key=lambda m: (_reference_distance(m, tokens, _typed_tokens),
                           m.parts))
        current = sorted(
            prepared.molds,
            key=lambda m: (_structural_distance(m, tokens), m.parts))
        order_equal = order_equal and reference == current
    for mold, tokens in pairs:
        if _structural_distance(mold, tokens) != _reference_distance(
                mold, tokens, _typed_tokens):
            mismatches += 1
    # Warm the per-mold token cache (prepared reuse), then time both.
    for mold, tokens in pairs[:len(prepared.molds)]:
        _structural_distance(mold, tokens)
    walls = {"reference": [], "current": []}
    for rep in range(THRESHOLDS["reps"]):
        order = ("reference", "current") if rep % 2 == 0 else (
            "current", "reference")
        for arm in order:
            start = time.perf_counter()
            if arm == "reference":
                total = sum(_reference_distance(m, t, _typed_tokens)
                            for m, t in pairs)
            else:
                total = sum(_structural_distance(m, t) for m, t in pairs)
            walls[arm].append(time.perf_counter() - start)
            assert total > 0
    median_ref = statistics.median(walls["reference"])
    median_cur = statistics.median(walls["current"])
    ratio = median_cur / median_ref
    checks = {"distance_equal": mismatches == 0,
              "rank_order_equal": order_equal,
              "microbench_ratio": ratio <= 0.50}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"molds": len(prepared.molds), "lines": len(lines),
               "pairs": len(pairs), "mismatches": mismatches,
               "median_reference_s": round(median_ref, 3),
               "median_current_s": round(median_cur, 3),
               "ratio": round(ratio, 3)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "verdict": verdict,
      "limit": "igualdade exaustiva corpus50 x linhas r14; cache "
               "aquecido declarado (reuso preparado/linhas)"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
