"""Internacao de extract_mold por linha (lru limitado).

Contexto: derivados por parts FALHOU 0,454>0,30 (negativo
preservado); residual Mold fresco+cached_property domina os
derivados no caminho plain, que re-extrai cada linha do corpus
por propose (perfil corpus50: 10151 linhas, 6869 unicas,
extracao fresca ~0,12-0,29s). Compostos ja internados por
shape; corpus plain nao. Evolucao: extract_mold cacheado por
linha (funcao pura, Mold frozen; mascaras internas somente
leitura, como nos compostos internados), sem slots/custom
init. Semantica/ordem/default intactos; oracle intocado.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs referencia pre-mudanca em todas as linhas
corpus50+linhas r14+sinteticas (incl. None), identidade na 2a
chamada, ordem/frequencias _molds_and_frequencies vs
referencia, igualdade pareada plain vs preparado r14 n=3
budget10 stub+batch25, microbench mediano 5x linhas corpus50
extracao+derivados typed/literal/mascaras (cache aquecido,
declarado; frio so reportado) ratio <=0,20 vs referencia
fresca. PASSOU iff igualdades E identidade E wall.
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
from collections import Counter
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "extract-mold-interning"
THRESHOLDS = {"microbench_median_ratio_max": 0.20, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive extract equality vs reference AND identity "
          "AND order/frequencies AND r14 paired equality plain vs "
          "prepared AND warmed microbench ratio<=0.20",
  "fixed_before_running": "2026-12-14"}
SYNTHETIC = ["", "   ", "# comment", "    pass",
             '"""doc"""', "return {name}", "x = '{name}' + y",
             "return a.b(c, 'x', 1.5)", "if x > 2:", "return 42",
             "total = amount + 1", "return name.strip().lower()"]


def _reference_extract(line):
    """Pre-change extract_mold, verbatim semantics, fresh Mold."""
    from aurix.evaluation.slotfill import Mold, _TOKEN
    stripped = line.strip()
    if not stripped or stripped.startswith(("#", '"""', "'''")):
        return None
    parts, slot_types, pos = [], [], 0
    for match in _TOKEN.finditer(stripped):
        kind = match.lastgroup
        text = match.group()
        if kind == "name" and keyword.iskeyword(text):
            continue
        if kind == "name" and stripped[:match.start()].rstrip(
        ).endswith("."):
            continue
        parts.append(stripped[pos:match.start()])
        parts.append("{" + str(kind) + "}")
        slot_types.append(str(kind))
        pos = match.end()
    parts.append(stripped[pos:])
    if not slot_types:
        return None
    return Mold(parts=tuple(parts), slot_types=tuple(slot_types))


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
    lines = [line for src in corpus for line in src.splitlines()]
    all_lines = lines + [line for inst in instances
                         for line in inst.source.splitlines()] + SYNTHETIC
    mismatches = identity_failures = 0
    for line in all_lines:
        got = sf.extract_mold(line)
        if got != _reference_extract(line):
            mismatches += 1
        if sf.extract_mold(line) is not got:
            identity_failures += 1
    # Order/frequencies vs reference single pass.
    seen, freq = {}, Counter()
    for line in lines:
        mold = _reference_extract(line)
        if mold is not None:
            seen.setdefault(mold)
            freq[mold] += 1
    got_molds, got_freq = sf._molds_and_frequencies(corpus)
    order_freq_equal = (got_molds == list(seen) and got_freq == freq)

    def pool(extract):
        total = 0
        for line in lines:
            mold = extract(line)
            if mold is not None:
                total += (len(mold.typed_tokens)
                          + len(mold.literal_tokens)
                          + mold._distance_masks[4])
        return total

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

    median_ref = bench(lambda: pool(_reference_extract))
    pool(sf.extract_mold)  # warm, declared
    median_new = bench(lambda: pool(sf.extract_mold))

    def clear_caches():
        for name in ("extract_mold", "_typed_tokens_for_parts",
                     "_literal_tokens_for_parts",
                     "_distance_masks_for_parts",
                     "_typed_tokens_tuple"):
            clear = getattr(getattr(sf, name, None),
                            "cache_clear", None)
            if clear is not None:
                clear()

    median_cold = bench(lambda: pool(sf.extract_mold),
                        clear=clear_caches)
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
              "identity": identity_failures == 0,
              "order_frequencies_equal": order_freq_equal,
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.20}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"lines": len(all_lines), "corpus_lines": len(lines),
               "unique_lines": len(set(lines)),
               "mismatches": mismatches,
               "identity_failures": identity_failures,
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
      "limit": "igualdade exaustiva linhas corpus50+r14+sinteticas, "
               "identidade, ordem/frequencias + pareada r14 n=3 "
               "budget10; microbench cache aquecido declarado, "
               "frio so reportado; pool contaminado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
