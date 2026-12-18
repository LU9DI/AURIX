"""Quorum shadow harness: offline fixture, frozen gate logic.

CI never downloads SQuAD; the real one-shot run is the research
runner against the official dev file
(docs/QUORUM_SHADOW_SQUAD_SLICE2.md).
"""

from aurix.evaluation.quorum_shadow import (
    evaluate_quorum_shadow, in_slice2_sample)
from aurix.evaluation.stopword_shadow import in_sample


def _fixture():
    """SQuAD-shaped: empty-AND queries, gold matches n-1 terms.

    Query ids are chosen inside slice 2 so the shadow arm is
    exercised deterministically offline.
    """
    paragraphs, q = [], 0
    for i in range(40):
        while not in_slice2_sample(f"q{q}"):
            q += 1
        paragraphs.append({
            "context": f"alfa{i} beta{i} gama{i} registro",
            "qas": [{"id": f"q{q}",
                     "question": f"alfa{i} beta{i} gama{i} delta{i}"}]})
        q += 1
        for j in range(12):
            paragraphs.append({
                "context": " ".join([f"alfa{i}"] * 20
                                    + [f"ruido{i}x{j}"]),
                "qas": []})
    return {"data": [{"title": "Fixture", "paragraphs": paragraphs}]}


def test_slice2_disjoint_from_spent_slices():
    ids = [f"q{i}" for i in range(5000)]
    share = sum(in_slice2_sample(i) for i in ids) / len(ids)
    assert 0.16 < share < 0.24
    assert not any(in_slice2_sample(i) and in_sample(i) for i in ids)


def test_shadow_gate_logic_and_promotion_blocked():
    result = evaluate_quorum_shadow(_fixture())
    assert result["eligible"] == 40
    assert result["default_unchanged"] == 40
    assert result["nonfired_identical"] == result["nonfired_total"]
    # Fixture is below the frozen power floors: gate must fail
    # closed on fired/failures, never silently pass.
    assert result["gate"]["fired_at_least_80"] is False
    assert result["gate_met"] is False
    assert "blocked" in result["promotion"]


def test_fired_records_paired_and_slice3_disjoint():
    from aurix.evaluation.quorum_shadow import in_slice_sample
    result = evaluate_quorum_shadow(_fixture())
    assert len(result["fired_records"]) == result["quorum_fired"]
    for rec in result["fired_records"]:
        assert rec["delta"] == (rec["shadow_rank"] is not None) - (
            rec["baseline_rank"] is not None)
        assert rec["quorum"] == len(rec["present_terms"]) - 1
    ids = [f"q{i}" for i in range(5000)]
    assert not any(in_slice_sample(i, 3) and in_slice2_sample(i)
                   for i in ids)
