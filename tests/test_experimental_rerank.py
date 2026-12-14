"""Opt-in score-band re-rank component (PR #122 rule, PR #124 evidence)."""
import pytest

from aurix.evaluation.experimental_rerank import EVIDENCE, score_band_rerank
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import propose_slotfill_repair

CLAMP = SkillInstance(
    instance_id="clamp",
    module_name="clamp",
    source=(
        'def clamp(value, low, high):\n'
        '    """Return value bounded to the inclusive [low, high] range."""\n'
        "    if value < low:\n        return low\n"
        "    if value > high:\n        return low\n"
        "    return value\n"
    ),
    test_source=(
        "from clamp import clamp\n\n"
        "def test_clamp():\n"
        "    assert clamp(5, 1, 10) == 5\n"
        "    assert clamp(0, 1, 10) == 1\n"
        "    assert clamp(99, 1, 10) == 10\n"
    ),
)
CORPUS = [
    "def cap(amount, ceiling):\n    if amount > ceiling:\n        return ceiling\n"
    "    return amount\n",
    'def normalise(name):\n    return name.strip().lower().replace(" ", "-")\n',
]


def test_rerank_round_robin_bands_stable_permutation():
    items = [("a", 10), ("b", 10), ("c", 5), ("d", 10), ("e", 5), ("f", 1)]
    out = score_band_rerank(items, lambda x: x[1])
    assert [x[0] for x in out] == ["a", "c", "f", "b", "e", "d"]
    assert sorted(out) == sorted(items)
    assert score_band_rerank([], lambda x: x) == []


def test_evidence_honest_no_gain_at_gate_budgets():
    assert EVIDENCE["gate_verdict"] == "FALHOU"
    for budget in (50, 100):
        assert (EVIDENCE["verified_at_budget_rerank"][budget]
                == EVIDENCE["verified_at_budget_default"][budget])
    assert EVIDENCE["verified_at_budget_rerank"][25] > \
        EVIDENCE["verified_at_budget_default"][25]


def test_opt_in_integration_verifies_within_budget():
    default = propose_slotfill_repair(CLAMP, CORPUS, confirm=True)
    assert default["experimental_score_band_rerank"] is False
    assert default["rerank_pool_generated"] == 0
    assert default["status"] == "verified_proposal"

    reranked = propose_slotfill_repair(
        CLAMP, CORPUS, confirm=True, max_candidates=100,
        experimental_score_band_rerank=True, rerank_pool_size=100)
    assert reranked["experimental_score_band_rerank"] is True
    assert reranked["rerank_pool_generated"] > reranked["candidates_tried"]
    assert reranked["status"] == "verified_proposal"
    assert reranked["proposal_line"] == "return high"
    assert reranked["candidates_tried"] <= 100
    records = reranked["candidate_records"]
    assert len(records) == reranked["candidates_tried"]
    assert [r["order"] for r in records] == list(
        range(1, len(records) + 1))
    assert records[-1]["correct"] is True
    assert not any(r["correct"] for r in records[:-1])


def test_rerank_pool_size_validated():
    with pytest.raises(ValueError):
        propose_slotfill_repair(
            CLAMP, CORPUS, confirm=True,
            experimental_score_band_rerank=True, rerank_pool_size=0)


def test_depth_cap_head_then_default_tail_permutation():
    items = [("a", 10), ("b", 10), ("c", 5), ("d", 10), ("e", 5), ("f", 1)]
    out = score_band_rerank(items, lambda x: x[1], depth_cap=1)
    assert [x[0] for x in out] == ["a", "c", "f", "b", "d", "e"]
    out2 = score_band_rerank(items, lambda x: x[1], depth_cap=2)
    assert [x[0] for x in out2] == ["a", "c", "f", "b", "e", "d"]
    assert sorted(out) == sorted(items) == sorted(out2)
    with pytest.raises(ValueError):
        score_band_rerank(items, lambda x: x[1], depth_cap=-1)


def test_depth_cap_integration_opt_in():
    reranked = propose_slotfill_repair(
        CLAMP, CORPUS, confirm=True, max_candidates=100,
        experimental_score_band_rerank=True, rerank_pool_size=100,
        rerank_depth_cap=2)
    assert reranked["rerank_depth_cap"] == 2
    assert reranked["status"] == "verified_proposal"
    assert reranked["proposal_line"] == "return high"
    with pytest.raises(ValueError):
        propose_slotfill_repair(
            CLAMP, CORPUS, confirm=True,
            experimental_score_band_rerank=True, rerank_depth_cap=-1)


def test_continuation_past_pool_recovers_default_coverage():
    # Pool of 1 cannot contain the correct candidate (default position
    # 38 on this fixture): pre-continuation the opt-in search truncated
    # at the pool and found nothing. Now it resumes in default order.
    reranked = propose_slotfill_repair(
        CLAMP, CORPUS, confirm=True, max_candidates=100,
        experimental_score_band_rerank=True, rerank_pool_size=1,
        rerank_depth_cap=2)
    assert reranked["status"] == "verified_proposal"
    assert reranked["proposal_line"] == "return high"
    assert reranked["rerank_pool_generated"] == 1
    assert reranked["rerank_continuation_tried"] == 37
    assert reranked["candidates_tried"] == 38


def test_head_cap_adaptive_bounds_dilution():
    items = [(c, s) for c, s in
             zip("abcdefgh", [10, 10, 10, 5, 5, 1, 1, 1])]
    out = score_band_rerank(items, lambda x: x[1], depth_cap=2, head_cap=3)
    # Head = first 3 of depth2 round-robin (a,d,f); rest default order.
    assert [x[0] for x in out] == ["a", "d", "f", "b", "c", "e", "g", "h"]
    assert sorted(out) == sorted(items)
    with pytest.raises(ValueError):
        score_band_rerank(items, lambda x: x[1], head_cap=-1)
