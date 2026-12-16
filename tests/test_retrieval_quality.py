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
        evaluate_retrieval(lambda q, k: range(1, 10_002), case, k=3)
    with pytest.raises(ValueError, match="mapping"):
        evaluate_retrieval(lambda q, k: [], ["q"], k=3)
    with pytest.raises(ValueError, match="1-1000"):
        evaluate_retrieval(lambda q, k: [], "q", k=3)


def test_compare_rankings_deltas_and_validation(tmp_path):
    from aurix.evaluation.retrieval_quality import compare_rankings

    store = SQLiteMemory(tmp_path / "memory.db")
    rare = store.add("s", "rare finding noted")
    for content in ("common filler words here", "common other stuff entirely",
                    "common more unrelated text"):
        store.add("s", content)

    def variant(bm25):
        return lambda q, k: [
            r["id"] for r in retrieve_memories(store, q, scope="s", limit=k, bm25=bm25)
        ]

    report = compare_rankings(
        {"default": variant(False), "bm25": variant(True)},
        [{"query": "rare common", "relevant": [rare]}],
        k=2,
    )
    assert report["baseline"] == "default"
    assert report["variants"]["default"]["delta_vs_baseline"]["mrr"] == 0.0
    # BM25 ranks the rare-term record first; default ties break by recency.
    assert report["variants"]["bm25"]["mrr"] == 1.0
    assert report["variants"]["bm25"]["delta_vs_baseline"]["mrr"] > 0
    assert any("real labelled corpus" in note for note in report["limitations"])
    case = [{"query": "q", "relevant": [1]}]
    for bad in ({"only": lambda q, k: []}, {"a": None, "b": lambda q, k: []},
                {"": lambda q, k: [], "b": lambda q, k: []}):
        with pytest.raises(ValueError, match="variant"):
            compare_rankings(bad, case)
    with pytest.raises(ValueError, match="baseline"):
        compare_rankings(
            {"a": lambda q, k: [], "b": lambda q, k: []}, case, baseline="zzz"
        )


def test_cases_validated_upfront_and_snapshotted():
    calls = []
    def search(q, k):
        calls.append(q)
        return [1]
    # Malformed later case: no search may run first.
    with pytest.raises(ValueError, match="relevant"):
        evaluate_retrieval(search, [{"query": "ok", "relevant": [1]},
                                    {"query": "bad", "relevant": [0]}])
    assert calls == []
    for bad_cases in (iter([{"query": "q", "relevant": [1]}]),
                      [{"query": "q", "relevant": [1, 1]}],
                      [{"query": "q", "relevant": [-1]}],
                      [{"query": "x" * 1001, "relevant": [1]}],
                      [{"query": "q", "relevant": list(range(1, 1002))}]):
        with pytest.raises(ValueError):
            evaluate_retrieval(search, bad_cases)
    assert calls == []
    # Search mutating the caller's list cannot drop later cases.
    cases = [{"query": "a", "relevant": [1]}, {"query": "b", "relevant": [1]}]
    def mutating(q, k):
        cases.clear()
        return [1]
    assert evaluate_retrieval(mutating, cases)["cases"] == 2
    with pytest.raises(ValueError, match="integer ids"):
        evaluate_retrieval(lambda q, k: [0], [{"query": "q", "relevant": [1]}])


def test_compare_rankings_same_snapshot_for_all_variants():
    from aurix.evaluation.retrieval_quality import compare_rankings
    cases = [{"query": "a", "relevant": [1]}, {"query": "b", "relevant": [1]}]
    def mutating(q, k):
        cases.clear()
        return [1]
    report = compare_rankings(
        {"base": mutating, "other": lambda q, k: [1]}, cases, k=1)
    assert report["cases"] == 2
    assert report["variants"]["other"]["mrr"] == 1.0
    with pytest.raises(ValueError, match="baseline"):
        compare_rankings({"a": lambda q, k: [], "b": lambda q, k: []},
                         [{"query": "q", "relevant": [1]}], baseline=[])


def test_compare_rankings_variant_snapshot_immune_to_mutation():
    from aurix.evaluation.retrieval_quality import compare_rankings
    variants = {}
    def mutating(q, k):
        variants["other"] = lambda q, k: [2]
        variants.pop("base", None)
        return [1]
    variants["base"] = mutating
    variants["other"] = lambda q, k: [1]
    report = compare_rankings(
        variants, [{"query": "a", "relevant": [1]}], k=1)
    # Original "other" is measured, not the replacement injected mid-run.
    assert report["variants"]["other"]["mrr"] == 1.0
    assert report["variants"]["other"]["delta_vs_baseline"]["mrr"] == 0.0


def test_ndcg_at_k_rewards_earlier_and_more_hits():
    import math
    cases = [{"query": "q", "relevant": [1, 2]}]
    perfect = evaluate_retrieval(lambda q, k: [1, 2, 3], cases, k=3)
    assert perfect["ndcg_at_k"] == 1.0
    assert perfect["per_case"][0]["ndcg_at_k"] == 1.0
    late = evaluate_retrieval(lambda q, k: [3, 1, 2], cases, k=3)
    expected = (1 / math.log2(3) + 1 / math.log2(4)) / (1 + 1 / math.log2(3))
    assert late["ndcg_at_k"] == round(expected, 4)
    assert evaluate_retrieval(lambda q, k: [3], cases, k=3)["ndcg_at_k"] == 0.0
    # Ideal capped at k: one slot, one hit at rank 1 is perfect.
    assert evaluate_retrieval(lambda q, k: [1], cases, k=1)["ndcg_at_k"] == 1.0
    from aurix.evaluation.retrieval_quality import compare_rankings
    report = compare_rankings(
        {"base": lambda q, k: [3, 1, 2], "other": lambda q, k: [1, 2, 3]},
        cases, k=3)
    assert report["variants"]["other"]["ndcg_at_k"] == 1.0
    assert report["variants"]["other"]["delta_vs_baseline"]["ndcg_at_k"] > 0


def test_map_at_k_hand_computed_and_in_compare():
    from aurix.evaluation.retrieval_quality import compare_rankings
    rankings = {"q1": [9, 1, 8, 2], "q2": [3, 4]}
    report = evaluate_retrieval(
        lambda q, k: rankings[q],
        [{"query": "q1", "relevant": [1, 2, 5]},
         {"query": "q2", "relevant": [3]}],
        k=4,
    )
    # q1 hits at ranks 2,4: AP=(1/2+2/4)/3=1/3 (relevant 5 beyond k penalises);
    # q2 hit at rank 1: AP=1. MAP=(1/3+1)/2.
    assert report["per_case"][0]["average_precision_at_k"] == round(1 / 3, 4)
    assert report["per_case"][1]["average_precision_at_k"] == 1.0
    assert report["map_at_k"] == round((1 / 3 + 1) / 2, 4)
    # Earlier second hit beats later one even at equal P/R/MRR/hit.
    cases = [{"query": "q", "relevant": [1, 2]}]
    early = evaluate_retrieval(lambda q, k: [1, 2, 9], cases, k=3)
    late = evaluate_retrieval(lambda q, k: [1, 9, 2], cases, k=3)
    assert early["map_at_k"] == 1.0
    assert late["map_at_k"] == round((1 + 2 / 3) / 2, 4)
    assert evaluate_retrieval(lambda q, k: [9], cases, k=3)["map_at_k"] == 0.0
    compared = compare_rankings(
        {"base": lambda q, k: [1, 9, 2], "other": lambda q, k: [1, 2, 9]},
        cases, k=3)
    assert compared["variants"]["other"]["map_at_k"] == 1.0
    assert compared["variants"]["other"]["delta_vs_baseline"]["map_at_k"] > 0


def test_f1_at_k_macro_hand_computed_and_in_compare():
    from aurix.evaluation.retrieval_quality import compare_rankings
    rankings = {"q1": [1, 2, 3, 4], "q2": [9, 8, 7]}
    report = evaluate_retrieval(
        lambda q, k: rankings[q],
        [{"query": "q1", "relevant": [2, 4, 5]},
         {"query": "q2", "relevant": [7]}],
        k=4,
    )
    # q1: P=1/2 R=2/3 -> F1=4/7; q2: P=1/4 R=1 -> F1=2/5. Macro mean.
    assert report["per_case"][0]["f1_at_k"] == round(4 / 7, 4)
    assert report["per_case"][1]["f1_at_k"] == round(2 / 5, 4)
    assert report["f1_at_k"] == round((4 / 7 + 2 / 5) / 2, 4)
    # Macro, not harmonic-of-means: one perfect + one zero case -> 0.5,
    # while harmonic(mean P=0.5, mean R=0.5) would also be 0.5; use
    # asymmetric case instead: P/R means 0.75/0.75 harmonic 0.75 != macro.
    mixed = evaluate_retrieval(
        lambda q, k: [1] if q == "a" else [9],
        [{"query": "a", "relevant": [1]}, {"query": "b", "relevant": [2]}],
        k=1,
    )
    assert mixed["f1_at_k"] == 0.5
    assert evaluate_retrieval(
        lambda q, k: [9], [{"query": "q", "relevant": [1]}], k=3
    )["f1_at_k"] == 0.0
    compared = compare_rankings(
        {"base": lambda q, k: [9, 1], "other": lambda q, k: [1, 2]},
        [{"query": "q", "relevant": [1, 2]}], k=2)
    assert compared["variants"]["other"]["f1_at_k"] == 1.0
    assert compared["variants"]["other"]["delta_vs_baseline"]["f1_at_k"] > 0


def test_compare_per_case_win_loss_tie_vs_baseline():
    from aurix.evaluation.retrieval_quality import compare_rankings
    cases = [{"query": q, "relevant": [i]} for q, i in
             [("q1", 1), ("q2", 2), ("q3", 3)]]
    base = {"q1": [9, 1], "q2": [2, 9], "q3": [3, 9]}
    other = {"q1": [1, 9], "q2": [9, 2], "q3": [3, 9]}  # win, loss, tie
    report = compare_rankings(
        {"base": lambda q, k: base[q], "other": lambda q, k: other[q]},
        cases, k=2)
    # Mean delta is 0, yet per-case outcomes show the churn behind it.
    assert report["variants"]["other"]["delta_vs_baseline"]["ndcg_at_k"] == 0.0
    for metric in ("ndcg_at_k", "map_at_k", "mrr"):
        assert report["variants"]["other"]["per_case_vs_baseline"][metric] == {
            "wins": 1, "losses": 1, "ties": 1, "sign_test_p": 1.0}
    # Precision/recall/hit identical per case: all ties.
    assert report["variants"]["other"]["per_case_vs_baseline"]["hit_rate_at_k"] == {
        "wins": 0, "losses": 0, "ties": 3, "sign_test_p": 1.0}
    # Baseline against itself: all ties, every metric.
    assert all(v == {"wins": 0, "losses": 0, "ties": 3, "sign_test_p": 1.0}
               for v in report["variants"]["base"]["per_case_vs_baseline"].values())


def test_r_precision_hand_computed_and_in_compare():
    from aurix.evaluation.retrieval_quality import compare_rankings
    rankings = {"q1": [9, 1, 8, 2], "q2": [3, 4]}
    report = evaluate_retrieval(
        lambda q, k: rankings[q],
        [{"query": "q1", "relevant": [1, 2, 5]},
         {"query": "q2", "relevant": [3]}],
        k=2,
    )
    # q1: R=3, top-3 has 1 hit -> 1/3 (P@2=1/2 differs); q2: R=1 -> 1.
    assert report["per_case"][0]["r_precision"] == round(1 / 3, 4)
    assert report["per_case"][0]["precision_at_k"] == 0.5
    assert report["per_case"][1]["r_precision"] == 1.0
    assert report["r_precision"] == round((1 / 3 + 1) / 2, 4)
    # Depth requested is max(k, R): with k=1, R=3 the harness still sees
    # ranks 2-3, while ranked/P@k stay capped at k.
    asked = []
    def search(q, limit):
        asked.append(limit)
        return [9, 1, 2][:limit]
    deep = evaluate_retrieval(search, [{"query": "q", "relevant": [1, 2, 3]}], k=1)
    assert asked == [3]
    assert deep["r_precision"] == round(2 / 3, 4)
    assert deep["per_case"][0]["ranked"] == [9]
    assert deep["precision_at_k"] == 0.0
    assert evaluate_retrieval(
        lambda q, k: [9], [{"query": "q", "relevant": [1]}], k=3
    )["r_precision"] == 0.0
    compared = compare_rankings(
        {"base": lambda q, k: [9, 1], "other": lambda q, k: [1, 2]},
        [{"query": "q", "relevant": [1, 2]}], k=2)
    assert compared["variants"]["other"]["r_precision"] == 1.0
    assert compared["variants"]["other"]["delta_vs_baseline"]["r_precision"] > 0
    assert compared["variants"]["other"]["per_case_vs_baseline"]["r_precision"] == {
        "wins": 1, "losses": 0, "ties": 0, "sign_test_p": 1.0}


def test_compare_sign_test_p_hand_computed():
    from aurix.evaluation.retrieval_quality import compare_rankings
    # 10 decisive cases, other wins 9 (relevant first vs second), loses 1,
    # plus 2 ties (excluded): p = 2*(C(10,0)+C(10,1))/2**10 = 22/1024.
    cases = [{"query": f"q{i}", "relevant": [i]} for i in range(1, 13)]
    def base(q, k):
        i = int(q[1:])
        return [i, 99] if i in (10, 11, 12) else [99, i]
    def other(q, k):
        i = int(q[1:])
        return [99, i] if i == 10 else [i, 99]
    report = compare_rankings({"base": base, "other": other}, cases, k=2)
    outcome = report["variants"]["other"]["per_case_vs_baseline"]["mrr"]
    assert outcome == {"wins": 9, "losses": 1, "ties": 2,
                       "sign_test_p": round(22 / 1024, 4)}
    # Symmetric: swapping roles gives the same p.
    swapped = compare_rankings({"other": other, "base": base}, cases, k=2)
    assert swapped["variants"]["base"]["per_case_vs_baseline"]["mrr"] == {
        "wins": 1, "losses": 9, "ties": 2, "sign_test_p": round(22 / 1024, 4)}
    # A 6/4 split is noise, not evidence: p = 2*sum_{i<=4} C(10,i)/1024.
    cases10 = cases[:10]
    def base6(q, k):
        i = int(q[1:])
        return [i, 99] if i > 6 else [99, i]
    def other6(q, k):
        i = int(q[1:])
        return [99, i] if i > 6 else [i, 99]
    noisy = compare_rankings({"base": base6, "other": other6}, cases10, k=2)
    assert noisy["variants"]["other"]["per_case_vs_baseline"]["mrr"] == {
        "wins": 6, "losses": 4, "ties": 0,
        "sign_test_p": round(2 * (1 + 10 + 45 + 120 + 210) / 1024, 4)}
