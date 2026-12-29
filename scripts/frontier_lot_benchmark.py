#!/usr/bin/env python3
"""Run frontier lot v2 with the current deterministic baseline.

Freeze order: the seal is computed and verified *before* scoring;
the runner is the shipped deterministic core
(``combined_dev_runner``: evidence extractor + sandbox executor),
unchanged after the lot is frozen. The seed comes from the
environment (operator-held, never committed).

Usage:
  AURIX_FRONTIER_SEED=... python scripts/frontier_lot_benchmark.py \
      [--seal seal.json] [--out manifest.json] [--dirty]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurix.agent_benchmark import run_benchmark, validate_manifest
from aurix.failure_triage import combined_dev_runner
from aurix.frontier_lot import (LOT_CONFIG, audit_report,
                                generate_lot, seal_lot, verify_seal)


def run(seed: str, runner=combined_dev_runner, *, dirty: bool = True,
        license_spdx: str = "NOASSERTION",
        seal: dict | None = None) -> dict:
    tasks = generate_lot(seed)
    frozen = seal_lot(tasks)
    if seal is not None:
        blockers = verify_seal(tasks, seal)
        if blockers:
            raise SystemExit(f"seal verification failed: {blockers}")
    manifest = run_benchmark(
        tasks, runner, config=LOT_CONFIG, dirty=dirty,
        license_spdx=license_spdx, unseen_tasks=True)
    manifest["lot_seal"] = frozen
    manifest["audit"] = audit_report(manifest)
    problems = validate_manifest(manifest)
    if problems:
        raise SystemExit(f"invalid manifest: {problems}")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal")
    parser.add_argument("--out", default="frontier-manifest.json")
    parser.add_argument("--dirty", action="store_true")
    parser.add_argument("--license-spdx", default="NOASSERTION")
    args = parser.parse_args()
    seed = os.environ.get("AURIX_FRONTIER_SEED", "")
    if not seed:
        print("AURIX_FRONTIER_SEED not set (operator-held seed)",
              file=sys.stderr)
        return 2
    seal = json.loads(Path(args.seal).read_text()) if args.seal \
        else None
    manifest = run(seed, dirty=args.dirty,
                   license_spdx=args.license_spdx, seal=seal)
    Path(args.out).write_text(json.dumps(manifest, indent=2,
                                         ensure_ascii=False))
    print(json.dumps({"totals": manifest["totals"],
                      "audit": manifest["audit"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
