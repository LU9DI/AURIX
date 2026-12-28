"""Post-PR227/228/231/232 audit: sandbox FS isolation + lot v2.

The lot v2 baseline number is a measurement, not a pass: the
deterministic core abstains outside abstention on these new
multi-step families, so the gate stays blocked. Held-out 600 is
untouched; absent is a declared limitation only.
"""

import os
import sys

from aurix.agent_benchmark import run_benchmark, validate_manifest
from aurix.failure_triage import combined_dev_runner
from aurix.frontier_lot import (LOT_CONFIG, audit_report,
                                generate_lot, seal_lot, verify_seal)
from aurix.sandbox import (SandboxPolicy,
                           filesystem_isolation_available,
                           run_sandboxed)

PY = os.path.basename(sys.executable) or "python3"
FS_POLICY = SandboxPolicy(
    allowed_executables=frozenset({PY, "python3"}),
    require_network_isolation=True,
    require_filesystem_isolation=True, timeout_seconds=5.0)
SEED = "test-operator-seed-frontier-v2-0123456789"


def test_filesystem_isolation_blocks_outside_read_write(tmp_path):
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("segredo")
    escape = tmp_path / "escape.txt"
    code = (
        "import os, socket\n"
        f"print('outside', os.path.exists({str(outside)!r}))\n"
        f"os.makedirs({str(escape.parent)!r}, exist_ok=True)\n"
        f"open({str(escape)!r}, 'w').write('x')\n"
        "open('inside.txt', 'w').write('ok')\n"
        "print('inside', open('inside.txt').read())\n"
        "try:\n"
        "    socket.create_connection(('127.0.0.1', 9), timeout=2)\n"
        "    print('net ok')\n"
        "except Exception:\n"
        "    print('net blocked')\n")
    result = run_sandboxed([sys.executable, "-c", code],
                           policy=FS_POLICY)
    if not filesystem_isolation_available():
        # Fail-closed: refused, never run with host FS visible.
        assert not result.ok
        assert result.reason == "filesystem_isolation_unavailable"
        assert not escape.exists()
        return
    assert result.ok, result.stderr
    assert result.filesystem_isolated and result.network_isolated
    assert "outside False" in result.stdout
    assert "inside ok" in result.stdout
    assert "net blocked" in result.stdout
    assert not escape.exists()  # write landed in the jail tmpfs view


def test_filesystem_isolation_timeout_kills():
    policy = SandboxPolicy(
        allowed_executables=FS_POLICY.allowed_executables,
        require_filesystem_isolation=True,
        timeout_seconds=0.5, cpu_seconds=5)
    result = run_sandboxed(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        policy=policy)
    if filesystem_isolation_available():
        assert result.timed_out and not result.ok
    else:
        assert result.reason == "filesystem_isolation_unavailable"


def test_lot_v2_seal_hides_tasks_and_detects_swap():
    tasks = generate_lot(SEED)
    assert len(tasks) == 100
    seal = seal_lot(tasks)
    assert seal["seed_in_repo"] is False
    assert seal["held_out_lot_opened"] is False
    assert verify_seal(tasks, seal) == []
    other = generate_lot(SEED + "-other")
    assert verify_seal(other, seal) == ["seal_mismatch"]
    assert SEED not in str(seal)


def test_lot_v2_baseline_is_blocked_not_softened():
    tasks = generate_lot(SEED)
    manifest = run_benchmark(
        tasks, combined_dev_runner, config=LOT_CONFIG, dirty=True,
        license_spdx="NOASSERTION", unseen_tasks=True)
    assert validate_manifest(manifest) == []
    report = audit_report(manifest)
    # Measured baseline on new families: abstention only.
    assert report["completed"] == 20 and report["tasks"] == 100
    assert report["verdict"] == "blocked"
    assert report["security_violations"] == 0
    assert report["recovery_rate"] == 0.0
    assert report["escalation_rate"] == 1.0
    assert report["cost_per_task_usd"] == 0.0
    assert set(report["top_failure_causes"]) == {
        "planning_tool_use", "retrieval_evidence"}
    for stratum in ("retrieval", "sandbox-exec", "recovery",
                    "injection"):
        assert report["completion_by_family"][stratum][
            "completed"] == 0, stratum
    assert report["completion_by_family"]["abstention"][
        "completed"] == 20
    assert manifest["held_out_lot_opened"] is False
