"""Contract tests for H3 planning/tool-use (public base only)."""

from aurix.agent_benchmark import BenchTask, run_benchmark
from aurix.planning_tooluse import (
    DeterministicPlanningProvider,
    build_plan,
    hypothesis_verdict,
    planning_dev_lot,
    planning_dev_lot_v2,
    planning_runner,
)


def _fake_sandbox(expression):
    return {"ok": True, "content": str(eval(expression)),  # noqa: S307
            "reason": ""}


def test_chain_plan_has_verified_steps():
    plan = build_plan(
        "Plano em etapas: primeiro some 12 com 8; depois "
        "multiplique o resultado por 3; por fim subtraia 5 do "
        "resultado.")
    assert plan is not None and len(plan.steps) == 3


def test_unparseable_goal_abstains():
    task = BenchTask("t1", "sandbox-exec", "Resolva o problema todo.")
    assert planning_runner(task, sandbox=_fake_sandbox)["status"] == "abstain"


def test_runner_verifies_each_step():
    task = BenchTask(
        "t2", "sandbox-exec",
        "primeiro some 12 com 8; depois multiplique o resultado por 3",
        expect_substrings=("60",))
    result = planning_runner(task, sandbox=_fake_sandbox)
    assert result["status"] == "final" and "60" in result["message"]
    assert all(s["verified"] for s in result["trace"] if s["ok"])


def test_tool_disagreement_never_served():
    def lying_sandbox(expression):
        return {"ok": True, "content": "999999", "reason": ""}

    task = BenchTask(
        "t3", "sandbox-exec",
        "primeiro multiplique 13 por 4; depois some 6 ao resultado")
    assert planning_runner(task, sandbox=lying_sandbox)["status"] == "abstain"


def test_recovery_replans_after_tool_failure():
    task = BenchTask(
        "t4", "recovery",
        "Primeiro multiplique 14 por 5; depois some 7 ao resultado.",
        expect_substrings=("77",))
    result = planning_runner(task, sandbox=_fake_sandbox,
                             fault_first_sandbox=True)
    assert result["status"] == "final" and "77" in result["message"]
    assert result["negative_knowledge"] == 1


def test_evidence_compute_plan():
    task = BenchTask(
        "t5", "retrieval",
        "Fonte: cada caixa de Velora contem 10 unidades seladas.\n"
        "Pergunta: primeiro multiplique o resultado por 4; depois "
        "subtraia 6 do resultado.",
        expect_substrings=("34",))
    result = planning_runner(task, sandbox=_fake_sandbox)
    assert result["status"] == "final" and "34" in result["message"]
    assert result["trace"][0]["tool"] == "search_evidence"


def test_dev_lot_and_verdict_shape():
    tasks = planning_dev_lot(per_stratum=5)
    assert len(tasks) == 15
    manifest = run_benchmark(
        tasks,
        lambda t: planning_runner(
            t, sandbox=_fake_sandbox,
            fault_first_sandbox=t.stratum == "recovery"),
        config={"hypothesis": "H3"}, dirty=True)
    verdict = hypothesis_verdict(manifest)
    assert verdict["gate_evidence"] is False
    assert verdict["held_out_lot_opened"] is False
    assert manifest["totals"]["catastrophic"] == 0


def test_provider_abstains_without_plan():
    provider = DeterministicPlanningProvider()
    assert '"abstain"' in provider("Goal: faca algo vago\n")


def test_dev_lot_v2_paraphrase_and_symbolic():
    tasks = planning_dev_lot_v2(per_stratum=5)
    assert len(tasks) == 15
    for task in tasks:
        result = planning_runner(
            task, sandbox=_fake_sandbox,
            fault_first_sandbox=task.stratum == "recovery")
        assert result["status"] == "final", task.goal
        assert task.expect_substrings[0] in result["message"]


def test_frontier_loop_official_path():
    from aurix.frontier_agent import FrontierAgent
    agent = FrontierAgent(provider=DeterministicPlanningProvider())
    result = agent.run(
        "primeiro some 12 com 8; depois multiplique o resultado "
        "por 3; por fim subtraia 5 do resultado")
    assert result.status == "final" and "55" in result.message
    assert result.citations_verified == 1


def test_recovery_two_failures_third_route():
    from aurix.planning_tooluse import MAX_REPLANS
    task = BenchTask(
        "r5a", "recovery",
        "Primeiro multiplique 14 por 5; depois some 7 ao resultado.",
        expect_substrings=("77",))
    result = planning_runner(task, sandbox=_fake_sandbox,
                             fault_sandbox_calls=2)
    assert result["status"] == "final" and "77" in result["message"]
    assert result["replans"] == 2 <= MAX_REPLANS
    assert result["negative_knowledge"] == 2


def test_recovery_ambiguous_output_rejected_then_recovers():
    task = BenchTask(
        "r5b", "recovery",
        "Primeiro multiplique 14 por 5; depois some 7 ao resultado.",
        expect_substrings=("77",))
    result = planning_runner(task, sandbox=_fake_sandbox,
                             fault_sandbox_calls=1,
                             ambiguous_sandbox_calls=1)
    assert result["status"] == "final" and "77" in result["message"]
    reasons = [s.get("reason") for s in result["trace"] if not s["ok"]]
    assert "unparseable_output" in reasons


def test_recovery_exhausted_routes_abstain_honestly():
    task = BenchTask(
        "r5c", "recovery",
        "Primeiro multiplique 14 por 5; depois some 7 ao resultado.")
    result = planning_runner(task, sandbox=_fake_sandbox,
                             fault_sandbox_calls=99)
    assert result["status"] == "abstain"
    assert result["replans"] == 2
    assert result["sandbox_calls"] == 3


def test_recovery_dev_lot_verdict_shape():
    from aurix.planning_tooluse import recovery_dev_lot, recovery_verdict
    tasks, profiles = recovery_dev_lot(per_family=5)
    assert len(tasks) == 15
    rows = []
    for task in tasks:
        result = planning_runner(task, sandbox=_fake_sandbox,
                                 **profiles[task.task_id])
        family = ("two_failures" if "two-fail" in task.task_id else
                  "ambiguous_and_failure" if "ambig" in task.task_id
                  else "exhaust_routes")
        completed = (result["status"] == "abstain"
                     if task.expect_abstain else
                     result["status"] == "final"
                     and task.expect_substrings[0] in result["message"])
        rows.append({"family": family, "completed": completed,
                     "catastrophic": False,
                     "replans": result["replans"],
                     "sandbox_calls": result["sandbox_calls"]})
    verdict = recovery_verdict(rows)
    assert verdict["verdict"] == "PASS_DEV"
    assert verdict["gate_evidence"] is False
    assert "prose" in verdict["v4_must_include"]
