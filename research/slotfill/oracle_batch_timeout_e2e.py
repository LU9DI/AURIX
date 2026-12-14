"""Oraculo batch: timeout por candidato dentro do subprocesso.

Hoje candidato que trava consome o timeout do batch inteiro
(timeout*batch+2) e cai no fallback individual. Hipotese ciclo3:
SIGALRM/setitimer por candidato dentro do runner marca o candidato
como falho (executed=test_count, mesma contabilidade do timeout
default) e o batch continua; quem engole a excecao (except
BaseException) ou bloqueia sinal ainda cai no fallback do pai.

Gate fixado ANTES de implementar/rodar (2026-12-14), timeout=1s:
PASSOU iff [errado, trava, correto] -> [(F,3),(F,3),(T,3)] com
launches==1 e wall<4s AND variante que engole BaseException mantem
vereditos iguais via fallback com wall<9s. Miss=FALHOU; opt-in.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from aurix.evaluation.ige01 import SkillInstance  # noqa: E402
from aurix.evaluation.slotfill import _run_oracle_batch  # noqa: E402

INST = SkillInstance(
    instance_id="batch-timeout", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n"
                "def test_b():\n    assert f(2, 2) == 4\n"
                "def test_c():\n    assert f(3, 2) == 5\n")
FIXED = "def f(a, b):\n    return a + b\n"
HANG = "def f(a, b):\n    while True:\n        pass\n"
SWALLOW = ("def f(a, b):\n    while True:\n        try:\n"
           "            while True:\n                pass\n"
           "        except BaseException:\n            continue\n")
EXPECTED = [(False, 3), (False, 3), (True, 3)]


def run(candidates):
    t = time.perf_counter()
    results, launches = _run_oracle_batch(INST, candidates, 1)
    return results, launches, round(time.perf_counter() - t, 3)


def main():
    r1, l1, w1 = run([INST.source, HANG, FIXED])
    r2, l2, w2 = run([INST.source, SWALLOW, FIXED])
    verdict = "PASSOU" if (r1 == EXPECTED and l1 == 1 and w1 < 4
                           and r2 == EXPECTED and w2 < 9) else "FALHOU"
    report = {"experiment": "oracle-batch-per-candidate-timeout",
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": {"timeout_seconds": 1,
                             "gate": "hang: verdicts exact, launches==1, "
                                     "wall<4; swallow: verdicts exact, "
                                     "wall<9 via fallback",
                             "fixed_before_running": "2026-12-14"},
              "hang": {"results": r1, "launches": l1, "wall_seconds": w1},
              "swallow": {"results": r2, "launches": l2,
                          "wall_seconds": w2},
              "verdict": verdict}
    out = pathlib.Path(__file__).parent / \
        "results-oracle-batch-timeout-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["hang"]), json.dumps(report["swallow"]), verdict)


if __name__ == "__main__":
    main()
