#!/usr/bin/env python3
"""Mede (mediana de N repetições, no mesmo processo) o ganho de cada ideia.

Cenários:
 A full_no_cache        : estágios 1k+5k+20k reconstruindo corpus/índice
 B full_warm_cache      : idem, cache quente (hash válido)
 C smoke_only_warm      : só triagem 1k (feedback rápido; NÃO aprova gate)
 D fault_staged_abort   : regressão injetada, parada cedo no smoke
 E fault_forced_all     : mesma regressão, comportamento antigo (roda tudo)

Uso: python3 benchmark.py [--repeats 7]
"""
import argparse
import json
import statistics
import time
from pathlib import Path

from aurix_test_speed import THRESHOLDS, run_stage, run_suite

CACHE = Path(__file__).parent / ".cache"


def timed(fn, repeats):
    walls, cpus, last = [], [], None
    for _ in range(repeats):
        w0, c0 = time.perf_counter(), time.process_time()
        last = fn()
        walls.append(time.perf_counter() - w0)
        cpus.append(time.process_time() - c0)
    return {
        "wall_median_s": round(statistics.median(walls), 4),
        "cpu_median_s": round(statistics.median(cpus), 4),
        "wall_min_s": round(min(walls), 4),
        "wall_max_s": round(max(walls), 4),
        "last": last,
    }


def forced_all_fault():
    # Comportamento antigo: roda todos os estágios mesmo já reprovado.
    return [run_stage(name, n, CACHE, True, inject_fault=True)["verdict"]
            for name, n in [("smoke", THRESHOLDS["smoke_n"]),
                            ("medium", THRESHOLDS["medium_n"]),
                            ("large", THRESHOLDS["large_n"])]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=7)
    args = ap.parse_args()
    run_suite(CACHE)  # aquece cache antes de medir B/C/D/E
    scenarios = {
        "A_full_no_cache": lambda: run_suite(CACHE, use_cache=False)["aborted_at"],
        "B_full_warm_cache": lambda: run_suite(CACHE)["aborted_at"],
        "C_smoke_only_warm": lambda: run_suite(CACHE, full=False)["aborted_at"],
        "D_fault_staged_abort": lambda: run_suite(
            CACHE, inject_fault=True)["aborted_at"],
        "E_fault_forced_all": forced_all_fault,
    }
    out = {name: timed(fn, args.repeats) for name, fn in scenarios.items()}
    base = out["A_full_no_cache"]["wall_median_s"]
    for name, r in out.items():
        r["speedup_vs_A"] = round(base / r["wall_median_s"], 2) \
            if r["wall_median_s"] else None
    print(json.dumps({"repeats": args.repeats, "scenarios": out},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
