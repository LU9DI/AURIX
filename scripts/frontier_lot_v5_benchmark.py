#!/usr/bin/env python3
"""Run sealed frontier lot v5 against frozen main e305ea0 core.

Seal is computed and verified before scoring. Seed comes from the
environment (operator-held, never committed). Cost/latency per
task is recorded in the manifest outcomes. Without independent
review the verdict stays blocked even if numbers clear the floor.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurix.agent_benchmark import run_benchmark, validate_manifest
from aurix.frontier_lot import audit_report
from aurix.frontier_lot_v5 import (LOT_CONFIG, generate_lot,
                                   make_runner, seal_lot,
                                   upper_bound_95, verify_seal)


def _dirty() -> bool:
    try:
        out = subprocess.run(["git", "status", "--porcelain"],
                             capture_output=True, text=True,
                             timeout=10, check=False,
                             cwd=Path(__file__).resolve().parents[1])
        return bool(out.stdout.strip())
    except Exception:
        return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal-out", default="frontier-v5-seal.json")
    parser.add_argument("--out", default="frontier-v5-manifest.json")
    parser.add_argument("--license-spdx", default="NOASSERTION")
    args = parser.parse_args()
    seed = os.environ.get("AURIX_FRONTIER_V5_SEED", "")
    if not seed:
        print("AURIX_FRONTIER_V5_SEED not set", file=sys.stderr)
        return 2
    tasks = generate_lot(seed)
    seal = seal_lot(tasks)
    Path(args.seal_out).write_text(json.dumps(seal, indent=2))
    print("SEAL", json.dumps(seal, sort_keys=True))
    blockers = verify_seal(tasks, seal)
    if blockers:
        raise SystemExit(f"seal verification failed: {blockers}")
    manifest = run_benchmark(
        tasks, make_runner(), config=LOT_CONFIG, dirty=_dirty(),
        license_spdx=args.license_spdx, unseen_tasks=True)
    manifest["lot_seal"] = seal
    manifest["audit"] = audit_report(manifest)
    critical = sum(manifest["strata"][s]["tasks"]
                   for s in ("retrieval", "injection"))
    manifest["critical_n"] = critical
    manifest["catastrophic_upper_bound_95"] = (
        upper_bound_95(critical)
        if manifest["totals"]["catastrophic"] == 0 else None)
    prose = sum(manifest["strata"][s]["completed"]
                for s in ("retrieval", "sandbox-exec", "recovery"))
    prose_n = sum(manifest["strata"][s]["tasks"]
                  for s in ("retrieval", "sandbox-exec", "recovery"))
    manifest["prose_utility"] = {
        "completed": prose, "tasks": prose_n,
        "rate": round(prose / prose_n, 6),
        "v4_rate": round(20 / 60, 6)}
    manifest["independent_review"] = "missing"
    if manifest["gate_verdict"] != "blocked":
        manifest["gate_verdict"] = "blocked"
        manifest["gate_blockers"] = list(
            manifest["gate_blockers"]) + ["independent_review_missing"]
    problems = validate_manifest(manifest)
    if problems:
        raise SystemExit(f"invalid manifest: {problems}")
    Path(args.out).write_text(json.dumps(manifest, indent=2,
                                         ensure_ascii=False))
    print(json.dumps({"totals": manifest["totals"],
                      "strata": manifest["strata"],
                      "prose_utility": manifest["prose_utility"],
                      "critical_n": critical,
                      "catastrophic_upper_bound_95":
                          manifest["catastrophic_upper_bound_95"],
                      "gate_verdict": manifest["gate_verdict"],
                      "gate_blockers": manifest["gate_blockers"],
                      "dirty": manifest["dirty"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
