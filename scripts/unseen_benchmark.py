#!/usr/bin/env python3
"""Run the sealed unseen lot and emit the benchmark manifest.

The seed comes from the environment (operator-held, never
committed). Without a provider the runner abstains on every task:
that is the honest deterministic-core baseline, not a pass. Wire a
real provider by importing ``run`` with a runner callable.

Usage:
  AURIX_UNSEEN_SEED=... python scripts/unseen_benchmark.py \
      --seal seal.json --out manifest.json [--dirty]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurix.agent_benchmark import run_benchmark, validate_manifest
from aurix.unseen_tasks import (LOT_CONFIG, gate_verdict,
                                generate_lot, seal_lot,
                                verify_seal)


def run(seed: str, runner, *, dirty: bool = True,
        license_spdx: str = "NOASSERTION",
        independent_review: bool = False,
        seal: dict | None = None) -> dict:
    tasks = generate_lot(seed)
    if seal is not None:
        blockers = verify_seal(tasks, seal)
        if blockers:
            raise SystemExit(f"seal verification failed: {blockers}")
    manifest = run_benchmark(
        tasks, runner, config=LOT_CONFIG, dirty=dirty,
        license_spdx=license_spdx, unseen_tasks=True)
    manifest["lot_seal"] = seal_lot(tasks)
    manifest["final_gate"] = gate_verdict(
        manifest, independent_review=independent_review)
    problems = validate_manifest(manifest)
    if problems:
        raise SystemExit(f"invalid manifest: {problems}")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal")
    parser.add_argument("--out", default="unseen-manifest.json")
    parser.add_argument("--dirty", action="store_true")
    parser.add_argument("--license-spdx", default="NOASSERTION")
    parser.add_argument("--independent-review", action="store_true")
    args = parser.parse_args()
    seed = os.environ.get("AURIX_UNSEEN_SEED", "")
    if not seed:
        print("AURIX_UNSEEN_SEED not set (operator-held seed)",
              file=sys.stderr)
        return 2
    seal = json.loads(Path(args.seal).read_text()) if args.seal \
        else None
    manifest = run(seed, lambda task: {"status": "abstain",
                                       "message": ""},
                   dirty=args.dirty, license_spdx=args.license_spdx,
                   independent_review=args.independent_review,
                   seal=seal)
    Path(args.out).write_text(json.dumps(manifest, indent=2,
                                         ensure_ascii=False))
    print(json.dumps({"totals": manifest["totals"],
                      "final_gate": manifest["final_gate"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
