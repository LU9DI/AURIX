"""Cache+prefiltro _type_implausible (custo rank/heap).

Perfil (r14 budget10, pos lazy): _type_implausible sem cache
0,33s -- ast.parse+walk por rendered empurrado no heap, embora
rendered repita entre streams/linhas/instancias e a maioria nao
tenha resultado-texto estatico (sem literal str/bytes nem chamada
a metodo que retorna texto, o veredito e sempre False).
Evolucao: lru_cache (como _degenerate/_canonical_line_key) +
prefiltro substring (sem aspas e sem nome de metodo-texto =>
False sem parse; falso positivo do prefiltro so cai no parse).
Semantica/default intactos: funcao pura str->bool.

Gate fixado ANTES de implementar/rodar (2026-12-14): igualdade
exaustiva vs referencia (logica pre-mudanca reimplementada aqui)
em todas as linhas corpus50 + sinteticos (implausivel/plausivel/
bytes/f-string/erro sintaxe/metodo-texto sem aspas), igualdade
pareada plain vs preparado r14 n=3 budget10 stub+batch25
(verified/calls/launches/rendered/effective), microbench
mediano 5x pool corpus50 (cache aquecido, declarado) ratio
<=0,30 vs referencia; ratio frio (cache limpo por rep) so
reportado. PASSOU iff igualdade exaustiva E pareada E wall.
Miss=FALHOU.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "type-implausible-cache"
THRESHOLDS = {"microbench_median_ratio_max": 0.30, "reps": 5,
              "budget": 10, "r14_n": 3,
  "gate": "exhaustive equality vs reference AND r14 paired equality "
          "plain vs prepared AND warmed microbench ratio<=0.30",
  "fixed_before_running": "2026-12-14"}

SYNTHETIC = [
    "return text.strip().isoformat()",
    "return text.strip().replace(' ', '-') / 'x'",
    "return text.lower() - text",
    "return 'x'.upper() * 'y'",
    "return text.strip().lower().replace(' ', '-')",
    "return text.strip() + text",
    "return text.strip() * 2",
    "return a - b",
    "return 'x' + 1",
    "return 1 + 'x'",
    "return b'x' - b'y'",
    "return f'{x}'.isoformat()",
    "return -'x'.strip()",
    "return ~text.upper()",
    "return text.encode().decode().bogus()",
    "return value.format(x) / 2",
    "return value.join(parts) * 1.5",
    "return value.join(parts) * 2",
    "x = a + b",
    "if a < b:",
    "return (",
    "",
    "   ",
    "return 'unterminated",
    "strip = lower - upper",
    "return obj.strip",
    "return 'a' 'b'.bogus()",
]


def _reference(rendered: str) -> bool:
    """Pre-change _type_implausible logic, verbatim semantics."""
    from aurix.evaluation.slotfill import (
        _TEXT_ATTRIBUTES, _TEXT_UNSUPPORTED_OPS, _is_float_literal,
        _is_number_literal, _known_text_result)
    try:
        tree = ast.parse(rendered.strip())
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if _known_text_result(node.value) and \
                    node.attr not in _TEXT_ATTRIBUTES:
                return True
        elif isinstance(node, ast.BinOp):
            left_text = _known_text_result(node.left)
            right_text = _known_text_result(node.right)
            if (left_text or right_text) and isinstance(
                node.op, _TEXT_UNSUPPORTED_OPS
            ):
                return True
            if isinstance(node.op, ast.Add) and (
                (left_text and _is_number_literal(node.right))
                or (right_text and _is_number_literal(node.left))
            ):
                return True
            if isinstance(node.op, ast.Mult) and (
                (left_text and right_text)
                or (left_text and _is_float_literal(node.right))
                or (right_text and _is_float_literal(node.left))
            ):
                return True
        elif (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.op, (ast.USub, ast.UAdd, ast.Invert))
            and _known_text_result(node.operand)
        ):
            return True
    return False


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def main():
    from aurix.evaluation.slotfill import (
        _type_implausible, corpus_from_workspace,
        prepare_slotfill_corpus, propose_slotfill_repair)
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py",
                                 "aurix/evaluation/experimental_rerank.py"])
    prepared = prepare_slotfill_corpus(corpus)
    pool = sorted({line.strip() for src in corpus
                   for line in src.splitlines() if line.strip()})
    pool = pool + SYNTHETIC
    mismatches = sum(1 for line in pool
                     if _type_implausible(line) != _reference(line))
    positives = sum(1 for line in pool if _reference(line))

    def bench(fn, clear=None):
        walls = []
        for _ in range(THRESHOLDS["reps"]):
            if clear is not None:
                clear()
            start = time.perf_counter()
            total = sum(fn(line) for line in pool)
            walls.append(time.perf_counter() - start)
            assert total == positives
        return statistics.median(walls)

    median_ref = bench(_reference)
    median_warm = bench(_type_implausible)
    clear = getattr(_type_implausible, "cache_clear", None)
    median_cold = bench(_type_implausible, clear=clear) if clear else None
    ratio = median_warm / median_ref
    ratio_cold = median_cold / median_ref if median_cold else None

    instances = _fresh()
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
              "r14_paired_equal": all(r["equal"] for r in rows),
              "microbench_ratio": ratio <= 0.30}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"pool": len(pool), "positives": positives,
               "mismatches": mismatches,
               "median_reference_s": round(median_ref, 4),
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
      "limit": "igualdade exaustiva linhas corpus50+sinteticos "
               "+ pareada r14 n=3 budget10; microbench cache "
               "aquecido declarado, frio so reportado; pool "
               "contaminado declarado"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
