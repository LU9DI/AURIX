"""Cache de dados derivados por parts (re-gate mascaras).

Contexto: cache por parte literal FALHOU 0,535>0,30 (negativo
preservado, ganho real 46%). Residual: no caminho plain
(default) cada propose reconstroi os molds do corpus via
extract_mold -- objetos novos, mesmas parts -- e typed_tokens/
literal_tokens/mascaras recomputam por instancia; molds
compostos internados ja preservam, corpus plain nao. Evolucao:
derivados cacheados por tupla de parts (typed/literal tupla e
frozenset imutaveis compartilhados; mascaras guardadas como
items imutaveis e dicts reconstruidos por mold, sem
compartilhar mutavel). Semantica/ordem/default intactos.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva typed+literal+mascaras vs referencia pre-mudanca em
molds corpus50+compostos top32, distancia fatia deterministica
x linhas r14, isolamento de mutacao dos dicts entre molds
frescos de mesmas parts, igualdade pareada plain vs preparado
r14 n=3 budget10 stub+batch25, microbench mediano 5x Mold
frescos do pool acessando typed+literal+mascaras (cache
aquecido, declarado; frio so reportado) ratio <=0,30 vs
referencia. PASSOU iff igualdades E isolamento E wall.
Miss=FALHOU.
"""
from __future__ import annotations

import importlib.util
import json
import keyword
import pathlib
import re
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "parts-derived-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.30, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive typed+literal+masks equality vs reference "
          "AND mutation isolation AND r14 paired equality plain "
          "vs prepared AND warmed microbench ratio<=0.30",
  "fixed_before_running": "2026-12-14"}
_SLOT = ("{name}", "{number}", "{string}")
_LITERAL_RE = re.compile(r"[A-Za-z_]\w*|[^\w\s]")


def _reference_derived(mold):
    """Pre-change typed/literal/masks, verbatim semantics."""
    from aurix.evaluation.slotfill import _TOKEN
    typed = []
    for part in mold.parts:
        if part in _SLOT:
            typed.append(("slot", part[1:-1]))
            continue
        pos = 0
        for match in _TOKEN.finditer(part):
            for char in part[pos:match.start()]:
                if not char.isspace():
                    typed.append(("literal", char))
            kind = str(match.lastgroup)
            if kind == "name" and keyword.iskeyword(match.group()):
                kind = "keyword"
            typed.append((kind, match.group()))
            pos = match.end()
        for char in part[pos:]:
            if not char.isspace():
                typed.append(("literal", char))
    literal_tokens = frozenset(
        token for part in mold.parts if part not in _SLOT
        for token in _LITERAL_RE.findall(part))
    literal: dict[str, int] = {}
    slot: dict[str, int] = {}
    for index, (kind, text) in enumerate(typed):
        masks = slot if kind == "slot" else literal
        masks[text] = masks.get(text, 0) | (1 << index)
    length = len(typed)
    masks = (literal, slot, (1 << length) - 1,
             1 << (length - 1) if length else 0, length)
    return tuple(typed), literal_tokens, masks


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
    mismatches = distance_mismatches = compared = 0
    for mold in molds:
        ref_typed, ref_literal, ref_masks = _reference_derived(mold)
        fresh = sf.Mold(parts=mold.parts, slot_types=mold.slot_types)
        if (fresh.typed_tokens != ref_typed
                or fresh.literal_tokens != ref_literal
                or fresh._distance_masks != ref_masks):
            mismatches += 1
    for mold in molds[::37]:
        for target in targets:
            compared += 1
            fresh = sf.Mold(parts=mold.parts,
                            slot_types=mold.slot_types)
            if sf._structural_distance(mold, target) != \
                    sf._structural_distance(fresh, target):
                distance_mismatches += 1
    # Mutation isolation: scribbling on one fresh mold's mask
    # dicts must not leak into another mold with the same parts.
    probe = molds[0]
    a = sf.Mold(parts=probe.parts, slot_types=probe.slot_types)
    a._distance_masks[0]["__probe__"] = 1
    a._distance_masks[1]["__probe__"] = 1
    b = sf.Mold(parts=probe.parts, slot_types=probe.slot_types)
    mutation_isolated = ("__probe__" not in b._distance_masks[0]
                         and "__probe__" not in b._distance_masks[1])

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
        total = 0
        for mold in molds:
            typed, literal, masks = _reference_derived(mold)
            total += len(typed) + len(literal) + masks[4]
        return total

    def new_pool():
        total = 0
        for mold in molds:
            fresh = sf.Mold(parts=mold.parts,
                            slot_types=mold.slot_types)
            total += (len(fresh.typed_tokens)
                      + len(fresh.literal_tokens)
                      + fresh._distance_masks[4])
        return total

    median_ref = bench(reference_pool)
    median_new = bench(new_pool)

    def clear_caches():
        for name in ("_typed_tokens_for_parts",
                     "_literal_tokens_for_parts",
                     "_distance_masks_for_parts",
                     "_typed_tokens_tuple"):
            clear = getattr(getattr(sf, name, None),
                            "cache_clear", None)
            if clear is not None:
                clear()

    median_cold = bench(new_pool, clear=clear_caches)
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
                "rendered": [c["rendered"] for c in r["candidate_records"]],
                "effective": r["effective_options"]}
        rows.append({"instance_id": inst.instance_id,
                     "equal": arms["plain"] == arms["prepared"],
                     "calls": arms["plain"]["calls"],
                     "verified": arms["plain"]["verified"]})
    checks = {"exhaustive_equal": mismatches == 0,
              "distance_equal": distance_mismatches == 0,
              "mutation_isolated": mutation_isolated,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.30}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"molds": len(molds), "targets": len(targets),
               "distance_compared": compared,
               "mismatches": mismatches,
               "distance_mismatches": distance_mismatches,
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
      "limit": "igualdade exaustiva typed+literal+mascaras molds "
               "corpus50+compostos top32, distancia fatia x linhas "
               "r14 + pareada r14 n=3 budget10; microbench Mold "
               "frescos cache aquecido declarado, frio so "
               "reportado; FALHOU 0,535 anterior preservado; "
               "pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
