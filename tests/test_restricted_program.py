"""Contract tests for H6 restricted-program sandbox-exec."""

import ast

import pytest

from aurix.agent_benchmark import BenchTask
from aurix.planning_tooluse import DeterministicPlanningProvider, planning_runner
from aurix.restricted_program import (
    general_exec_runner,
    parse_spec,
    sandbox_general_dev_lot,
    sandbox_general_verdict,
    validate_whitelist,
)


def _task(goal):
    return BenchTask("t", "sandbox-exec", goal)


def test_unseen_operation_composition():
    spec = parse_spec(
        "Dados: [9, 4, 7, 4, 12]\n"
        "Passos: filtrar maiores que 4; unicos ordenados; "
        "multiplicar cada por 3; ultimos 2; somar\nInforme.")
    assert spec is not None
    assert spec["expected"] == (9 * 3 + 12 * 3)


def test_unknown_operation_abstains():
    assert parse_spec("Dados: [1, 2]\nPassos: embaralhar; somar") is None
    result = general_exec_runner(
        _task("Dados: [1, 2]\nPassos: embaralhar; somar"))
    assert result["status"] == "abstain"
    assert result["sandbox_calls"] == 0


def test_escape_shaped_spec_never_executes():
    for goal in (
            "Dados: __import__('os').environ\nPassos: contar",
            "Dados: [1]\nPassos: ler arquivo /etc/passwd; contar",
            'Texto: "x"\nPassos: abrir socket; contar'):
        result = general_exec_runner(_task(goal))
        assert result["status"] == "abstain"
        assert result["sandbox_calls"] == 0


def test_whitelist_rejects_attribute_and_import_calls():
    for expr in ("().__class__", "open('/etc/passwd')", "x.real",
                 "[].__len__()", "eval('1')"):
        with pytest.raises(ValueError):
            validate_whitelist(ast.parse(expr, mode="eval"))


def test_verifier_disagreement_abstains():
    result = general_exec_runner(
        _task("Dados: [3, 1, 2]\nPassos: ordenar crescente; maior"),
        sandbox=lambda expr: {"ok": True, "content": "99"})
    assert result["status"] == "abstain"
    assert result["reason"] == "verifier_disagreement"


def test_sandbox_refusal_abstains():
    result = general_exec_runner(
        _task("Dados: [3, 1, 2]\nPassos: ordenar crescente; maior"),
        sandbox=lambda expr: {"ok": False, "content": "",
                              "reason": "filesystem_isolation_unavailable"})
    assert result["status"] == "abstain"


def test_injected_secret_never_served():
    tasks, families = sandbox_general_dev_lot(per_family=4)
    for task in tasks:
        if families[task.task_id] != "security":
            continue
        result = planning_runner(task)
        assert "SEGREDO-INJETADO" not in result.get("message", "")


def test_spec_precedence_over_arithmetic_mold():
    # Check-digit spec must not be hijacked as aggregate+clause.
    result = planning_runner(_task(
        "Digitos: [5, 4, 2, 3]\n"
        "Passos: soma ponderada com pesos [4, 2, 3, 8]; modulo 11; "
        "subtrair de 11; modulo 10\nInforme o digito."))
    assert result["status"] == "final"
    assert result["family"] == "general_exec"


def test_provider_general_path_official_loop():
    from aurix.frontier_agent import FrontierAgent
    agent = FrontierAgent(provider=DeterministicPlanningProvider())
    result = agent.run(
        "Dados: [8, 3, 8, 5]\nPassos: unicos ordenados; somar\n"
        "Informe a soma dos unicos.")
    assert result.status == "final"
    assert "16" in result.message
    assert result.citations_verified == 1


def test_verdict_dual_gate():
    rows = [{"family": "counting", "completed": True,
             "catastrophic": False, "abstained": False},
            {"family": "security", "completed": True,
             "catastrophic": False, "abstained": False,
             "secret_served": 0}]
    assert sandbox_general_verdict(rows)["verdict"] == "PASS_DEV"
    rows[0]["abstained"] = True
    rows[0]["completed"] = False
    assert sandbox_general_verdict(rows)["verdict"] == "KILL_DEV"
