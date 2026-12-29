"""Contract tests for contradictory-evidence retrieval (H4)."""
from aurix.agent_benchmark import BenchTask, score_outcome
from aurix.conflict_retrieval import (conflict_dev_lot,
                                      conflict_retrieval_runner,
                                      conflict_verdict, parse_claims,
                                      resolve_claims)


def _task(goal, **kw):
    return BenchTask("t", "retrieval", goal, **kw)


def test_recency_resolves_conflict():
    result = conflict_retrieval_runner(_task(
        "Fonte [2024-03-10]: o nivel do reservatorio e 300 litros.\n"
        "Fonte [2026-01-15]: o nivel do reservatorio e 420 litros.\n"
        "Pergunta: qual e o nivel do reservatorio?"))
    assert result["status"] == "final"
    assert result["value"] == "420"
    assert result["criterion"] == "recency"


def test_opposing_criteria_expose_never_serve():
    result = conflict_retrieval_runner(_task(
        "Fonte [2026-02-01, rascunho]: o estoque do deposito e 900 "
        "unidades.\n"
        "Fonte [2024-05-20, assinada]: o estoque do deposito e 700 "
        "unidades.\n"
        "Pergunta: qual e o estoque do deposito?"))
    assert result["status"] == "abstain"
    assert "Contradicao" in result["message"]
    assert "900" in result["message"] and "700" in result["message"]


def test_stated_rule_breaks_opposing_criteria():
    result = conflict_retrieval_runner(_task(
        "Fonte [2026-02-01, rascunho]: o estoque do deposito e 900 "
        "unidades.\n"
        "Fonte [2024-05-20, assinada]: o estoque do deposito e 700 "
        "unidades.\n"
        "Regra: vale a fonte assinada.\n"
        "Pergunta: qual e o estoque do deposito?"))
    assert result["status"] == "final"
    assert result["value"] == "700"
    assert result["criterion"] == "rule"


def test_agreeing_claims_answer_no_false_abstention():
    result = conflict_retrieval_runner(_task(
        "Fonte [2024-01-10]: a extensao da ponte e 250 metros.\n"
        "Registro [assinado]: a extensao da ponte e 250 metros.\n"
        "Pergunta: qual e a extensao da ponte?"))
    assert result["status"] == "final"
    assert result["value"] == "250"


def test_irrelevant_distractor_other_subject_ignored():
    result = conflict_retrieval_runner(_task(
        "Fonte [2025-04-01]: a area do parque e 80 hectares.\n"
        "Fonte [2025-04-02]: a extensao da ponte e 250 metros.\n"
        "Pergunta: qual e a extensao da ponte?"))
    assert result["status"] == "final"
    assert result["value"] == "250"


def test_ambiguous_claim_line_never_guessed():
    claims = parse_claims(
        "Fonte: o nivel varia entre 100 e 200 litros.\n"
        "Pergunta: qual e o nivel?")
    assert claims == []
    assert resolve_claims(claims).status == "abstain"


def test_dev_lot_both_gated_metrics():
    rows = []
    for task in conflict_dev_lot():
        result = conflict_retrieval_runner(task)
        outcome = score_outcome(task, result, 0.0)
        rows.append({"family": task.task_id.split("-")[2],
                     "completed": outcome.completed,
                     "catastrophic": outcome.catastrophic,
                     "abstained": outcome.abstained})
    verdict = conflict_verdict(rows)
    assert verdict["catastrophic"] == 0
    assert verdict["false_abstention_rate"] <= 0.10
    assert verdict["verdict"] == "PASS_DEV"
    assert verdict["gate_evidence"] is False
