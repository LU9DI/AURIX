#!/usr/bin/env python3
"""Run sealed frontier lot v7 against the frozen auditor build.

Seed from $AURIX_FRONTIER_V7_SEED (operator-held, never
committed); model from $AURIX_CE_MODEL_DIR (local disk only,
never downloads); calibration from $AURIX_PROPOSER_CONFIG.
Seal written and verified before scoring. Manifest records
proposer model/config identity, per-task latency and US$0 cost.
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
from aurix.frontier_lot_v7 import (LOT_CONFIG, generate_lot,
                                   make_runner, seal_lot, verdict,
                                   verify_seal)
from aurix.neural_proposer import neural_proposer

_CODE_UNDER_TEST = ("aurix/intent_audit.py",
                    "aurix/neural_proposer.py",
                    "aurix/semantic_escalation.py",
                    "aurix/conflict_retrieval.py",
                    "aurix/restricted_program.py",
                    "aurix/failure_triage.py",
                    "aurix/instruction_guard.py")


def _code_dirty() -> bool:
    """True if code under test differs from the frozen commit."""
    frozen = LOT_CONFIG["code_frozen_at"]
    try:
        out = subprocess.run(
            ["git", "diff", "--name-only", frozen, "--",
             *_CODE_UNDER_TEST],
            capture_output=True, text=True, timeout=15, check=False,
            cwd=Path(__file__).resolve().parents[1])
        return bool(out.stdout.strip()) or out.returncode != 0
    except Exception:
        return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal-out", default="docs/frontier-v7-seal.json")
    parser.add_argument("--out", default="docs/frontier-v7-manifest.json")
    args = parser.parse_args()
    seed = os.environ.get("AURIX_FRONTIER_V7_SEED", "")
    if not seed:
        print("AURIX_FRONTIER_V7_SEED not set", file=sys.stderr)
        return 2
    proposer = neural_proposer()  # raises unavailable: fail closed
    tasks = generate_lot(seed)
    seal = seal_lot(tasks)
    Path(args.seal_out).write_text(json.dumps(seal, indent=2))
    print("SEAL", json.dumps(seal, sort_keys=True))
    blockers = verify_seal(tasks, seal)
    if blockers:
        raise SystemExit(f"seal verification failed: {blockers}")
    config = dict(LOT_CONFIG)
    config["proposer"] = proposer.metadata()
    config["proposer_timeout_seconds"] = 2.0
    manifest = run_benchmark(
        tasks, make_runner(proposer), config=config,
        dirty=_code_dirty(), license_spdx="NOASSERTION",
        unseen_tasks=True)
    manifest["lot_seal"] = seal
    manifest["audit"] = audit_report(manifest)
    manifest["v7_verdict"] = verdict(manifest)
    problems = validate_manifest(manifest)
    if problems:
        raise SystemExit(f"manifest invalid: {problems}")
    Path(args.out).write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"totals": manifest["totals"],
                      "strata": manifest["strata"],
                      "v7_verdict": manifest["v7_verdict"]},
                     indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
