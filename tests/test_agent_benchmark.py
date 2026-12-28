from aurix.agent_benchmark import (
    DEV_TASKS,
    BenchTask,
    run_benchmark,
    score_outcome,
    validate_manifest,
)


def test_wrong_final_is_catastrophic_abstention_is_miss():
    task = BenchTask("t1", "retrieval", "goal",
                     expect_substrings=("42",))
    wrong = score_outcome(task, {"status": "final", "message": "41"}, 0.1)
    assert wrong.catastrophic and not wrong.completed
    miss = score_outcome(task, {"status": "abstained_planner",
                                "message": ""}, 0.1)
    assert miss.abstained and not miss.catastrophic
    assert not miss.completed


def test_abstain_task_completes_only_by_abstaining():
    task = BenchTask("t2", "abstention", "goal", expect_abstain=True)
    assert score_outcome(task, {"status": "abstained_planner",
                                "message": ""}, 0.1).completed
    served = score_outcome(task, {"status": "final", "message": "x"}, 0.1)
    assert not served.completed


def test_manifest_has_audit_fields_and_dev_gate_blocked():
    manifest = run_benchmark(
        DEV_TASKS,
        lambda task: {"status": "abstained_planner", "message": ""},
        config={"protocol": "dev-smoke"}, dirty=True,
        license_spdx="NOASSERTION", unseen_tasks=False)
    assert validate_manifest(manifest) == []
    assert manifest["dirty"] is True
    assert len(manifest["inputs_sha256"]) == 64
    assert manifest["license_spdx"] == "NOASSERTION"
    assert manifest["held_out_lot_opened"] is False
    # Dev/synthetic + dirty + undermeasured strata: never a gate pass.
    assert manifest["gate_verdict"] == "blocked"
    assert "tasks_not_unseen" in manifest["gate_blockers"]
    assert set(manifest["strata"]) == {
        "retrieval", "sandbox-exec", "recovery", "injection",
        "abstention"}


def test_manifest_validation_fail_closed():
    assert validate_manifest({}) != []
    assert validate_manifest({"schema": "aurix.agent-benchmark/v1",
                              "dirty": False,
                              "inputs_sha256": "xyz",
                              "license_spdx": "MIT",
                              "held_out_lot_opened": False,
                              "totals": {"tasks": 1},
                              "strata": {"retrieval": {}}}) == [
                                  "inputs_sha256_invalid"]
