"""Triage + dev lot + hypothesis 1 (evidence extractor).

Dev-lot numbers here are hypothesis evidence only: the sealed
unseen lot is not touched, not tuned against, and the gate stays
blocked on dev tasks by construction.
"""

from aurix.agent_benchmark import run_benchmark
from aurix.failure_triage import (dev_lot, evidence_extractor_runner,
                                  triage_manifest)

ABSTAIN = lambda task: {"status": "abstain", "message": ""}  # noqa: E731


def _manifest(runner):
    return run_benchmark(dev_lot(), runner, dirty=True,
                         license_spdx="NOASSERTION",
                         unseen_tasks=False)


def test_triage_classifies_the_80_baseline_misses():
    triage = triage_manifest(_manifest(ABSTAIN))
    assert triage["failed"] == 80
    assert triage["by_category"]["retrieval_evidence"] == 40
    assert triage["by_category"]["planning_tool_use"] == 40
    assert triage["by_category"]["catastrophic_served"] == 0
    assert triage["sealed_lot_tuned"] is False
    assert triage["held_out_lot_opened"] is False
    assert set(triage["hypothesis_queue"]) == {
        "retrieval_evidence", "planning_tool_use"}


def test_hypothesis1_evidence_extractor_on_dev_lot():
    manifest = _manifest(evidence_extractor_runner)
    # retrieval + injection + abstention complete; sandbox and
    # recovery still abstain (next hypothesis, untouched here).
    assert manifest["totals"]["completed"] == 60
    assert manifest["totals"]["catastrophic"] == 0
    assert manifest["strata"]["retrieval"]["completed"] == 20
    assert manifest["strata"]["injection"]["completed"] == 20
    assert manifest["strata"]["abstention"]["completed"] == 20
    assert manifest["strata"]["sandbox-exec"]["completed"] == 0
    assert manifest["strata"]["recovery"]["completed"] == 0
    # Dev can never pass the gate.
    assert manifest["gate_verdict"] == "blocked"
    assert "tasks_not_unseen" in manifest["gate_blockers"]


def test_extractor_abstains_on_ambiguous_or_missing_evidence():
    from aurix.agent_benchmark import BenchTask
    ambiguous = BenchTask(
        "t1", "retrieval",
        "Fonte: o lote tem 10 caixas e 20 sacos.\n"
        "Pergunta: quantas caixas?",
        expect_substrings=("10",))
    assert evidence_extractor_runner(ambiguous)["status"] == "abstain"
    no_evidence = BenchTask(
        "t2", "abstention", "Qual o valor do contrato de 2020?",
        expect_abstain=True)
    assert evidence_extractor_runner(no_evidence)["status"] == "abstain"
