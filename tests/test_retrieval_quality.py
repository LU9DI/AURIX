"""Retrieval-quality measurement (README Roadmap item 5)."""

import pytest

from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory


def test_metrics_hand_computed():
    rankings = {"q1": [1, 2, 3, 4], "q2": [9, 8, 7]}
    report = evaluate_retrieval(
        lambda query, k: rankings[query],
        [
            {"query": "q1", "relevant": [2, 4, 5]},
            {"query": "q2", "relevant": [7]},
        ],
        k=4,
    )
    # q1: hits {2,4} -> P@4=0.5 R@4=2/3 RR=1/2 ; q2: hits {7} -> P=0.25 R=1 RR=1/3
    assert report["precision_at_k"] == 0.375
    assert report["recall_at_k"] == round((2 / 3 + 1) / 2, 4)
    assert report["mrr"] == round((0.5 + 1 / 3) / 2, 4)
    assert report["hit_rate_at_k"] == 1.0


def test_duplicates_count_once_and_validation():
    report = evaluate_retrieval(
        lambda query, k: [1, 1, 1], [{"query": "q", "relevant": [1]}], k=3
    )
    assert report["per_case"][0]["ranked"] == [1]
    assert report["precision_at_k"] == round(1 / 3, 4)
    with pytest.raises(ValueError, match="relevant"):
        evaluate_retrieval(lambda q, k: [], [{"query": "q", "relevant": []}])
    with pytest.raises(ValueError, match="k must"):
        evaluate_retrieval(lambda q, k: [], [{"query": "q", "relevant": [1]}], k=0)


def test_lexical_memory_retrieval_measured(tmp_path):
    store = SQLiteMemory(tmp_path / "memory.db")
    ids = {}
    for label, content in [
        ("clamp", "clamp bounds a value to the inclusive low high range"),
        ("slug", "slugify makes a lowercase hyphen separated slug"),
        ("invoice", "invoice total sums item prices with tax"),
        ("daemon", "daemon guard waits when available memory is low"),
        ("patch", "patch proposal is verified in a disposable worktree"),
    ]:
        ids[label] = store.add("bench", content)

    def search(query: str, k: int) -> list[int]:
        return [r["id"] for r in retrieve_memories(store, query, scope="bench", limit=k)]

    report = evaluate_retrieval(
        search,
        [
            {"query": "clamp value range", "relevant": [ids["clamp"]]},
            {"query": "lowercase slug hyphen", "relevant": [ids["slug"]]},
            {"query": "invoice tax total", "relevant": [ids["invoice"]]},
            {"query": "memory guard daemon", "relevant": [ids["daemon"]]},
            {"query": "verified patch worktree", "relevant": [ids["patch"]]},
        ],
        k=3,
    )
    assert report["hit_rate_at_k"] == 1.0
    assert report["recall_at_k"] == 1.0
    assert report["mrr"] >= 0.5


def test_malformed_search_output_rejected():
    case = [{"query": "q", "relevant": [1]}]
    for bad in ([True], ["1"], [1.0], "1", None, 1):
        with pytest.raises(ValueError, match="integer ids"):
            evaluate_retrieval(lambda q, k, b=bad: b, case, k=3)
    with pytest.raises(ValueError, match="over 10000"):
        evaluate_retrieval(lambda q, k: range(10_001), case, k=3)
    with pytest.raises(ValueError, match="mapping"):
        evaluate_retrieval(lambda q, k: [], ["q"], k=3)
    with pytest.raises(ValueError, match="1-1000"):
        evaluate_retrieval(lambda q, k: [], "q", k=3)
