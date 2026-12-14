"""Oraculo batch maior (25/50 vs 10): wall micro + blast radius, gate pre-reg.

oracle_batch_size ja aceita 1..50 (default opt-in 10); falta evidencia
p/ recomendar maior. Startup ~0,35s/launch domina o micro, entao
batch maior deve cortar wall quase proporcional aos launches. Custo:
crash (os._exit) num candidato derruba o batch inteiro p/ fallback
individual (hang nao: SIGALRM/candidato ja resolve dentro do batch).

Gate fixado ANTES de rodar (2026-12-14): 100 candidatos errados
triviais, 3 reps sequenciais ordem rotativa, tamanhos 10/25/50;
PASSOU iff vereditos iguais em tudo AND launches exatos 10/4/2 por rep
AND mediana wall 25<=0.85*mediana10 AND mediana50<=0.90*mediana25 AND
crash no 1o candidato: launches==1+size e vereditos exatos p/ cada
size (blast radius medido, nao escondido). Miss=FALHOU; tamanho
default segue 10, maior e opt-in explicito, sem claim held-out.
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from aurix.evaluation.ige01 import SkillInstance  # noqa: E402
from aurix.evaluation.slotfill import _run_oracle_batch  # noqa: E402

INST = SkillInstance(
    instance_id="batch-size", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n")
CRASHER = "import os\nos._exit(3)\ndef f(a, b):\n    return a + b\n"
N, REPS, SIZES = 100, 3, (10, 25, 50)


def main():
    rows = []
    for rep in range(REPS):
        order = SIZES[rep % 3:] + SIZES[:rep % 3]
        for size in order:
            verdicts, launches = [], 0
            t = time.perf_counter()
            for i in range(0, N, size):
                r, launched = _run_oracle_batch(
                    INST, [INST.source] * size, 30)
                verdicts += r
                launches += launched
            rows.append({"rep": rep, "size": size, "launches": launches,
                         "verdicts": [list(v) for v in verdicts],
                         "wall_seconds": round(time.perf_counter() - t, 3)})
            print(rep, size, rows[-1]["wall_seconds"], launches, flush=True)
    crash = []
    for size in SIZES:
        r, launches = _run_oracle_batch(
            INST, [CRASHER] + [INST.source] * (size - 1), 30)
        crash.append({"size": size, "launches": launches,
                      "verdicts": [list(v) for v in r]})
        print("crash", size, launches, flush=True)
    med = {str(s): statistics.median(r["wall_seconds"] for r in rows
                                     if r["size"] == s) for s in SIZES}
    checks = {
        "verdicts_equal": len({json.dumps(r["verdicts"]) for r in rows}) == 1,
        "launches_exact": all(r["launches"] == N // r["size"] for r in rows),
        "wall_25": med["25"] <= 0.85 * med["10"],
        "wall_50": med["50"] <= 0.90 * med["25"],
        "crash_blast_radius": all(
            c["launches"] == 1 + c["size"]
            and c["verdicts"] == [[False, 1]] * c["size"] for c in crash),
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": "oracle-batch-size-micro-sequential",
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": {"n": N, "reps": REPS, "sizes": list(SIZES),
                             "gate": "verdicts equal AND launches exact "
                                     "10/4/2 AND median25<=0.85*median10 "
                                     "AND median50<=0.90*median25 AND "
                                     "crash launches==1+size exact",
                             "fixed_before_running": "2026-12-14"},
              "rows": rows, "crash": crash, "median_wall_seconds": med,
              "ratios": {"25_over_10": round(med["25"] / med["10"], 4),
                         "50_over_25": round(med["50"] / med["25"], 4)},
              "checks": checks, "verdict": verdict,
              "limit": "micro trivial sequencial; held-out so batch10 "
                       "medido, maior nao extrapolado"}
    out = pathlib.Path(__file__).parent / \
        "results-oracle-batch-size-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(med), report["ratios"], checks, verdict)


if __name__ == "__main__":
    main()
