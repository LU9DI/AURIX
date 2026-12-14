"""Oraculo batch: wall sequencial micro A/B, gate pre-registrado.

Ciclo1 PASSOU launches 61 vs 577 mas wall mediano pool4 foi maior no
arm (57,0 vs 43,7s). Diagnostico: startup Python nesta maquina
~0,2-0,5s/oraculo trivial e invalidate_caches() por candidato no
runner batch custa dezenas de ms (scan de sys.path). Hipotese ciclo2:
carregar candidato/teste via spec_from_file_location (sem tocar
sys.path nem invalidate_caches) torna o batch mais rapido em wall,
nao so em launches.

Gate fixado ANTES do fix/rodar (2026-12-14): 50 candidatos errados
triviais, 3 reps alternando ordem default/batch10 sequencial (sem
pool, sem contencao entre bracos); PASSOU iff vereditos iguais nas 3
reps AND mediana wall batch <= 0.5 * mediana wall default.
Miss=FALHOU; opt-in, default intacto.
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
from aurix.evaluation.slotfill import _run_oracle_batch, _run_oracle_counted  # noqa: E402

INST = SkillInstance(
    instance_id="batch-wall", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n")
N, REPS, BATCH = 50, 3, 10


def main():
    rows = []
    for rep in range(REPS):
        arms = ("default", "batch") if rep % 2 == 0 else ("batch", "default")
        for arm in arms:
            t = time.perf_counter()
            if arm == "default":
                verdicts = [_run_oracle_counted(INST, INST.source, 30)
                            for _ in range(N)]
                launches = N
            else:
                verdicts, launches = [], 0
                for i in range(0, N, BATCH):
                    r, launched = _run_oracle_batch(
                        INST, [INST.source] * BATCH, 30)
                    verdicts += r
                    launches += launched
            rows.append({"rep": rep, "arm": arm, "launches": launches,
                         "verdicts": [list(v) for v in verdicts],
                         "wall_seconds": round(time.perf_counter() - t, 3)})
            print(rows[-1]["rep"], arm, rows[-1]["wall_seconds"], flush=True)
    med = {arm: statistics.median(r["wall_seconds"] for r in rows
                                  if r["arm"] == arm)
           for arm in ("default", "batch")}
    equal = len({json.dumps(r["verdicts"]) for r in rows}) == 1
    verdict = "PASSOU" if equal and med["batch"] <= 0.5 * med["default"] \
        else "FALHOU"
    report = {"experiment": "oracle-batch-wall-micro-sequential",
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": {"n": N, "reps": REPS, "batch": BATCH,
                             "gate": "verdicts equal AND median batch "
                                     "wall <= 0.5*default",
                             "fixed_before_running": "2026-12-14"},
              "rows": rows, "median_wall_seconds": med,
              "ratio": round(med["batch"] / med["default"], 4),
              "verdict": verdict}
    out = pathlib.Path(__file__).parent / \
        "results-oracle-batch-wall-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(med), "ratio", report["ratio"], verdict)


if __name__ == "__main__":
    main()
