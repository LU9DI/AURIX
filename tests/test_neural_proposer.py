"""Contract tests for the neural proposer (fake scorer, no model).

CI has no model on disk: these tests pin the interface contract --
proposes only, floor approves, unavailable/timeout fail-closed,
metadata recorded -- with a deterministic injected scorer. Real
model behaviour is measured on dev/sealed lots, never in CI.
"""
import pytest

from aurix.agent_benchmark import BenchTask
from aurix.neural_proposer import (CrossEncoderProposer,
                                   OnnxCrossEncoderScorer,
                                   ProposerUnavailable, extract_ask,
                                   load_config)
from aurix.semantic_escalation import composed_runner, semantic_runner


def task(goal, stratum="retrieval"):
    return BenchTask("t-1", stratum, goal)


class FakeScorer:
    """Relevant pairs score high; signature/op by keyword overlap."""

    model_id = "fake-cross-encoder"
    model_sha256 = "0" * 64

    def __call__(self, pairs):
        scores = []
        for query, passage in pairs:
            q = set(query.lower().split())
            p = set(passage.lower().split())
            scores.append(float(len(q & p)) - 2.0)
        return scores


def proposer():
    config = load_config()
    config.update({"rel_threshold": -1.0, "completeness_floor": -3.0,
                   "sig_margin": 0.5, "op_threshold": -2.0,
                   "op_margin": 0.1})
    return CrossEncoderProposer(scorer=FakeScorer(), config=config)


def test_extract_ask_without_marker():
    text = "Os valores foram [1, 2]. Qual e a soma dos valores?"
    assert extract_ask(text) == "Qual e a soma dos valores?"
    assert extract_ask("Dados aqui.\nPergunta: qual e o total?") \
        == "qual e o total?"


def test_unavailable_model_fails_closed_never_downloads(monkeypatch):
    monkeypatch.delenv("AURIX_CE_MODEL_DIR", raising=False)
    with pytest.raises(ProposerUnavailable):
        OnnxCrossEncoderScorer()
    with pytest.raises(ProposerUnavailable):
        OnnxCrossEncoderScorer("/nonexistent/model-dir")


def test_metadata_recorded_in_result():
    goal = ("Um levantamento registrou os valores [10, 20, 30] "
            "em campo.\nPergunta: Qual e a soma de todos os valores?")
    result = semantic_runner(task(goal, "sandbox-exec"),
                             proposer=proposer())
    assert result["status"] == "final"
    assert "60" in result["message"]
    assert result["proposer_meta"]["kind"] == "neural-cross-encoder"
    assert result["proposer_meta"]["model_id"] == "fake-cross-encoder"
    assert result["proposer_meta"]["config_sha256"]
    assert result["cost_usd"] == 0.0
    assert "proposer_latency_ms" in result


def test_conflict_without_tiebreak_still_abstains_terminal():
    goal = ("Um morador afirmou que o nivel do reservatorio de "
            "Alvorada e de 500 litros. Outro morador afirmou que "
            "o nivel do reservatorio de Alvorada e de 300 litros.\n"
            "Pergunta: qual e o nivel do reservatorio de Alvorada?")
    result = composed_runner(task(goal), proposer=proposer())
    assert result["status"] == "abstain"
    assert result["criterion"] == "unresolved_conflict"


def test_proposer_error_abstains_fail_closed():
    class Broken:
        def __call__(self, pairs):
            raise RuntimeError("model crashed")

    broken = CrossEncoderProposer(scorer=Broken(),
                                  config=load_config())
    goal = ("Um morador afirmou que o nivel do reservatorio de "
            "Alvorada e de 500 litros.\n"
            "Pergunta: qual e o nivel do reservatorio de Alvorada?")
    result = semantic_runner(task(goal), proposer=broken)
    assert result["status"] == "abstain"
    assert result["criterion"].startswith("proposer_error")


def test_ambiguous_intent_abstains():
    class Flat:
        def __call__(self, pairs):
            return [0.0] * len(pairs)

    flat = CrossEncoderProposer(scorer=Flat(), config=load_config())
    goal = ("Os valores anotados foram [4, 8, 15].\n"
            "Pergunta: faca algo com esses numeros?")
    assert flat.propose_spec(goal) is None
