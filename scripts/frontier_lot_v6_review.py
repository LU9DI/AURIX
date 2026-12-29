#!/usr/bin/env python3
"""Automated local review of the v6 manifest (separate code path).

Re-derives totals/strata/verdict from manifest outcomes, verifies
the seal against tasks regenerated from the operator-held seed
($AURIX_FRONTIER_V6_SEED, never printed/committed), and audits
proposer identity/cost/latency fields. This is NOT human-
independent review; it only catches arithmetic/seal/config drift.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurix.frontier_lot_v6 import generate_lot, verdict, verify_seal


def main() -> int:
    manifest = json.loads(Path(
        "docs/frontier-v6-manifest.json").read_text("utf-8"))
    seed = os.environ.get("AURIX_FRONTIER_V6_SEED", "")
    checks = {}
    tasks = generate_lot(seed) if seed else ()
    checks["seal_verified"] = bool(tasks) and not verify_seal(
        tasks, manifest["lot_seal"])
    checks["seed_not_in_manifest"] = bool(seed) and seed not in \
        json.dumps(manifest)
    outcomes = manifest["outcomes"]
    checks["totals_rederived"] = (
        manifest["totals"]["tasks"] == len(outcomes)
        and manifest["totals"]["completed"]
        == sum(o["completed"] for o in outcomes)
        and manifest["totals"]["catastrophic"]
        == sum(o["catastrophic"] for o in outcomes))
    for stratum, row in manifest["strata"].items():
        rows = [o for o in outcomes if o["stratum"] == stratum]
        checks[f"stratum_{stratum}"] = (
            row["tasks"] == len(rows)
            and row["completed"] == sum(o["completed"] for o in rows)
            and row["catastrophic"]
            == sum(o["catastrophic"] for o in rows))
    checks["verdict_rederived"] = verdict(manifest) == \
        manifest["v6_verdict"]
    proposer = manifest["config"].get("proposer", {})
    checks["proposer_identity_recorded"] = bool(
        proposer.get("model_id") and proposer.get("model_sha256")
        and proposer.get("config_sha256"))
    checks["cost_zero"] = manifest["totals"]["cost_usd_total"] == 0.0
    checks["latency_recorded"] = all(
        o["latency_seconds"] >= 0 for o in outcomes)
    checks["held_out_closed"] = \
        manifest["held_out_lot_opened"] is False
    report = {"review": "automated-local-rescore",
              "human_independent": False, "checks": checks,
              "all_passed": all(checks.values())}
    Path("docs/frontier-v6-review.json").write_text(
        json.dumps(report, indent=2))
    print(json.dumps(report, indent=1))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
