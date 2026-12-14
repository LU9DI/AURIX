"""Consolidacao rank/distancia (custo rank).

Perfil (r14 budget10): rank_key 28105 chamadas,
_structural_distance 23174, sorted 1485. Residuais por chamada:
len(typed_tokens)+all_bits/top_bit recomputados e .get de dict
no laco interno da distancia; mold_kind (strip/split/iskeyword)
por mold por linha no filtro; token_weight math.log por token
de overlap. Evolucao: mascaras cacheadas carregam
(all_bits, top_bit, comprimento), locais no laco,
Mold.statement_kind cached_property, pesos IDF pre-computados
em dict por propose (mesma expressao float, default df=0).
Semantica/ordem/default intactos.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva distancia vs DP de referencia e statement_kind vs
referencia em molds corpus50+compostos top32 x linhas r14,
igualdade pareada plain vs preparado r14 n=3 budget10
stub+batch25 (ordem rendered inclusa), microbench mediano 5x
distancia pool inteiro ratio <=0,90 vs referencia bit-parallel
pre-mudanca reimplementada aqui. PASSOU iff igualdades E wall.
Miss=FALHOU.
"""
from __future__ import annotations

import importlib.util
import json
import keyword
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "rank-consolidation"
THRESHOLDS = {"microbench_median_ratio_max": 0.90, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive distance+kind equality vs reference AND r14 "
          "paired equality plain vs prepared AND microbench "
          "ratio<=0.90",
  "fixed_before_running": "2026-12-14"}


def _reference_distance(mold, target_tokens) -> int:
    """Pre-change bit-parallel distance, verbatim semantics."""
    mold_length = len(mold.typed_tokens)
    if mold_length == 0:
        return len(target_tokens)
    literal_masks, slot_masks = _REF_MASKS[id(mold)]
    all_bits = (1 << mold_length) - 1
    top_bit = 1 << (mold_length - 1)
    positive = all_bits
    negative = 0
    score = mold_length
    for target_kind, target_text in target_tokens:
        equal = literal_masks.get(target_text, 0) | slot_masks.get(
            target_kind, 0)
        x_vertical = equal | negative
        x_horizontal = (((equal & positive) + positive) ^ positive) | equal
        positive_horizontal = negative | ~(x_horizontal | positive)
        negative_horizontal = positive & x_horizontal
        if positive_horizontal & top_bit:
            score += 1
        if negative_horizontal & top_bit:
            score -= 1
        positive_horizontal = ((positive_horizontal << 1) | 1) & all_bits
        negative_horizontal = (negative_horizontal << 1) & all_bits
        positive = (negative_horizontal
                    | ~(x_vertical | positive_horizontal)) & all_bits
        negative = positive_horizontal & x_vertical
    return score


_REF_MASKS: dict[int, tuple[dict[str, int], dict[str, int]]] = {}


def _reference_kind(mold) -> str:
    first = mold.parts[0].strip() if mold.parts else ""
    if not first:
        return "expr"
    head = first.strip().split(" ")[0].rstrip(":") if first.strip() else ""
    return head if keyword.iskeyword(head) else "expr"


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def main():
    from aurix.evaluation.slotfill import (
        _compose_molds, _structural_distance, _typed_tokens,
        corpus_from_workspace, extract_fragments,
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
    molds = list(prepared.molds)
    seen = set(molds)
    for base in prepared.molds[:32]:
        for mold, _frag in _compose_molds(base, fragments):
            if mold not in seen:
                seen.add(mold)
                molds.append(mold)
    for mold in molds:
        literal_masks: dict[str, int] = {}
        slot_masks: dict[str, int] = {}
        for index, (kind, text) in enumerate(mold.typed_tokens):
            masks = slot_masks if kind == "slot" else literal_masks
            masks[text] = masks.get(text, 0) | (1 << index)
        _REF_MASKS[id(mold)] = (literal_masks, slot_masks)
    targets = [_typed_tokens(line.strip())
               for inst in instances
               for line in inst.source.splitlines() if line.strip()]
    distance_mismatches = 0
    kind_mismatches = 0
    compared = 0
    for mold in molds:
        if mold.statement_kind != _reference_kind(mold):
            kind_mismatches += 1
        for target in targets:
            compared += 1
            if _structural_distance(mold, target) != \
                    _reference_distance(mold, target):
                distance_mismatches += 1

    def bench(fn):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            start = time.perf_counter()
            total = sum(fn(mold, target)
                        for mold in molds for target in targets)
            walls.append(time.perf_counter() - start)
            assert total > 0
        return statistics.median(walls)

    # Reference masks prebuilt above, mirroring the pre-change
    # cached_property read; only per-call overhead differs.
    median_ref = bench(_reference_distance)
    median_new = bench(_structural_distance)
    ratio = median_new / median_ref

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
    checks = {"distance_equal": distance_mismatches == 0,
              "kind_equal": kind_mismatches == 0,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.90}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"molds": len(molds), "targets": len(targets),
               "compared": compared,
               "distance_mismatches": distance_mismatches,
               "kind_mismatches": kind_mismatches,
               "median_reference_s": round(median_ref, 4),
               "median_new_s": round(median_new, 4),
               "ratio": round(ratio, 3),
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva molds corpus50+compostos top32 "
               "x linhas r14 + pareada r14 n=3 budget10; "
               "microbench referencia com mascaras pre-construidas "
               "espelhando cache pre-mudanca; pool contaminado "
               "declarado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
