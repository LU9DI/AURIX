"""AZTI-20 shadow harness: offline fixture, frozen gate logic.

CI never downloads SQuAD; the real one-shot run is the research
runner against the official dev file (docs/STOPWORD_SHADOW_AZTI20.md).
"""

import pytest

from aurix.evaluation.stopword_shadow import (
    evaluate_shadow, in_sample, parse_squad)


def _fixture():
    """SQuAD-shaped: gold paragraphs + one-term repeaters.

    Query ids are chosen inside the AZTI-20 sample so the shadow
    arm is exercised deterministically offline.
    """
    paragraphs, q = [], 0
    for i in range(40):
        while not in_sample(f"q{q}"):
            q += 1
        paragraphs.append({
            "context": f"vacina{i} campanha{i} posto{i} registro",
            "qas": [{"id": f"q{q}",
                     "question": f"o que e vacina{i} para "
                                 f"campanha{i} em posto{i}"}]})
        q += 1
        for j in range(12):
            paragraphs.append({
                "context": " ".join([f"vacina{i}"] * 20
                                    + [f"ruido{i}x{j}"]),
                "qas": []})
    return {"data": [{"title": "Fixture", "paragraphs": paragraphs}]}


def test_parse_fail_closed():
    with pytest.raises(ValueError):
        parse_squad({"data": []})
    with pytest.raises(ValueError):
        parse_squad({"data": [{"title": "T", "paragraphs": [
            {"context": "x", "qas": [{"id": "a", "question": "q?"},
                                     {"id": "a",
                                      "question": "q2?"}]}]}]})


def test_shadow_recovers_failures_without_regression():
    result = evaluate_shadow(_fixture())
    assert result["eligible"] == 40
    assert result["rescue_fired"] == 40
    assert result["failing_queries"] == 40
    assert result["failing_shadow_recall_at_10"] == 1.0
    assert result["passing_regressions"] == 0
    assert result["nonrescue_identical"] == result["nonrescue_total"]
    assert result["default_unchanged"] == 40
    assert result["gate_met"] is True
    assert "none" in result["promotion"]


def test_sample_is_deterministic_20_percent():
    ids = [f"q{i}" for i in range(5000)]
    share = sum(in_sample(i) for i in ids) / len(ids)
    assert 0.16 < share < 0.24
    assert all(in_sample(i) == in_sample(i) for i in ids[:50])
