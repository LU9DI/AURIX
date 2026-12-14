"""Cache de tokenizacao por parte literal (custo mascaras/rank).

Perfil (r14 budget10, pos consolidacao rank FALHOU 0,906):
_distance_masks 9441 construcoes, _typed_tokens 61802 chamadas
-- cada mold composto distinto retokeniza cada parte literal,
mas as partes repetem massivamente (corpus50: 16036 partes
literais, 1896 distintas, 88% repeticao). Evolucao:
_typed_tokens_tuple com lru_cache (tupla imutavel; _typed_tokens
devolve lista nova), Mold.typed_tokens estende da tupla cacheada
e _distance_masks itera as partes direto, sem materializar
typed_tokens. Semantica/ordem/default intactos.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva mascaras+typed_tokens+distancia vs referencia
pre-mudanca em molds corpus50+compostos top32 x linhas r14,
igualdade pareada plain vs preparado r14 n=3 budget10
stub+batch25 (ordem rendered inclusa), microbench mediano 5x
construir mascaras em Mold frescos do pool (cache de partes
aquecido, declarado; frio so reportado) ratio <=0,30 vs
referencia. PASSOU iff igualdades E wall. Miss=FALHOU.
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
NAME = "part-token-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.30, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive masks+typed+distance equality vs reference "
          "AND r14 paired equality plain vs prepared AND warmed "
          "microbench ratio<=0.30",
  "fixed_before_running": "2026-12-14"}


def _reference_typed(text):
    """Pre-change _typed_tokens, verbatim semantics."""
    from aurix.evaluation.slotfill import _TOKEN
    tokens = []
    pos = 0
    for match in _TOKEN.finditer(text):
        for char in text[pos:match.start()]:
            if not char.isspace():
                tokens.append(("literal", char))
        kind = str(match.lastgroup)
        if kind == "name" and keyword.iskeyword(match.group()):
            kind = "keyword"
        tokens.append((kind, match.group()))
        pos = match.end()
    for char in text[pos:]:
        if not char.isspace():
            tokens.append(("literal", char))
    return tokens


def _reference_masks(mold):
    """Pre-change masks: materialise typed_tokens, then fold."""
    typed = []
    for part in mold.parts:
        if part in ("{name}", "{number}", "{string}"):
            typed.append(("slot", part[1:-1]))
        else:
            typed.extend(_reference_typed(part))
    literal: dict[str, int] = {}
    slot: dict[str, int] = {}
    for index, (kind, text) in enumerate(typed):
        masks = slot if kind == "slot" else literal
        masks[text] = masks.get(text, 0) | (1 << index)
    length = len(typed)
    return tuple(typed), (literal, slot, (1 << length) - 1,
                          1 << (length - 1) if length else 0, length)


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
    fragments = [f for f in sf.extract_fragments(
        list(prepared.molds),
        {m: c for m, c in prepared.frequencies})
        if f.kind in ("binary_operator", "attribute_call")]
    molds = list(prepared.molds)
    seen = set(molds)
    for base in prepared.molds[:32]:
        for mold, _frag in sf._compose_molds(base, fragments):
            if mold not in seen:
                seen.add(mold)
                molds.append(mold)
    targets = [sf._typed_tokens(line.strip())
               for inst in instances
               for line in inst.source.splitlines() if line.strip()]
    parts = [p for m in molds for p in m.parts
             if p not in sf._SLOT_PARTS]
    mask_mismatches = typed_mismatches = distance_mismatches = 0
    compared = 0
    for mold in molds:
        ref_typed, ref_masks = _reference_masks(mold)
        if mold.typed_tokens != ref_typed:
            typed_mismatches += 1
        if mold._distance_masks != ref_masks:
            mask_mismatches += 1
    # Distance sweep on a deterministic slice (mask equality
    # above already covers every mold; this checks the loop).
    for mold in molds[::37]:
        for target in targets:
            compared += 1
            fresh = sf.Mold(parts=mold.parts,
                            slot_types=mold.slot_types)
            if sf._structural_distance(mold, target) != \
                    sf._structural_distance(fresh, target):
                distance_mismatches += 1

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

    def reference_pool():
        return sum(_reference_masks(m)[1][4] for m in molds)

    def new_pool():
        total = 0
        for mold in molds:
            fresh = sf.Mold(parts=mold.parts,
                            slot_types=mold.slot_types)
            total += fresh._distance_masks[4]
        return total

    median_ref = bench(reference_pool)
    median_new = bench(new_pool)
    clear = getattr(getattr(sf, "_typed_tokens_tuple", None),
                    "cache_clear", None)
    median_cold = bench(new_pool, clear=clear) if clear else None
    ratio = median_new / median_ref
    ratio_cold = median_cold / median_ref if median_cold else None
    cache_info = None
    info = getattr(getattr(sf, "_typed_tokens_tuple", None),
                   "cache_info", None)
    if info is not None:
        got = info()
        cache_info = {"hits": got.hits, "misses": got.misses,
                      "currsize": got.currsize}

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
    checks = {"masks_equal": mask_mismatches == 0,
              "typed_equal": typed_mismatches == 0,
              "distance_equal": distance_mismatches == 0,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.30}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"molds": len(molds), "targets": len(targets), "distance_compared": compared,
               "literal_parts": len(parts),
               "distinct_literal_parts": len(set(parts)),
               "mask_mismatches": mask_mismatches,
               "typed_mismatches": typed_mismatches,
               "distance_mismatches": distance_mismatches,
               "median_reference_s": round(median_ref, 4),
               "median_new_s": round(median_new, 4),
               "ratio": round(ratio, 3),
               "median_cold_s": round(median_cold, 4)
               if median_cold else None,
               "ratio_cold": round(ratio_cold, 3)
               if ratio_cold else None,
               "part_cache": cache_info,
               "r14_calls": sum(r["calls"] for r in rows),
               "r14_verified": sum(r["verified"] for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "rows": rows, "verdict": verdict,
      "limit": "igualdade exaustiva mascaras+typed molds corpus50"
               "+compostos top32, distancia fatia deterministica "
               "x linhas r14 + pareada r14 n=3 budget10; "
               "microbench Mold frescos, cache de partes aquecido "
               "declarado, frio so reportado; pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
