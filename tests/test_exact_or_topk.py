"""Exact OR top-k (WAND shadow): identical to full accumulation,
with measured pruning.  Synthetic only; no spent holdout touched.
"""

import random

import pytest

from aurix.exact_or_topk import build_ordered_postings, exact_or_topk


def _full(postings, limit, seq, exclude=()):
    scores, matched = {}, {}
    for posting in postings:
        for key, score in posting.items():
            if key in exclude:
                continue
            scores[key] = scores.get(key, 0.0) + score
            matched[key] = matched.get(key, 0) + 1
    ranked = sorted(scores, key=lambda k: (-scores[k], seq[k]))
    return [(k, scores[k], matched[k]) for k in ranked[:limit]]


def test_exact_vs_full_randomised_with_ties_and_exclude():
    rng = random.Random(20261217)
    for trial in range(60):
        n_docs = rng.randint(0, 120)
        seq = {f"d{i}": i for i in range(n_docs)}
        postings = []
        for _ in range(rng.randint(0, 5)):
            posting = {}
            for i in range(n_docs):
                if rng.random() < 0.3:
                    # Small score set forces exact ties on seq.
                    posting[f"d{i}"] = rng.choice([0, 1, 2, 5, 10])
            postings.append(posting)
        limit = rng.randint(1, 15)
        exclude = {f"d{i}" for i in range(n_docs) if rng.random() < 0.05}
        result = exact_or_topk(
            build_ordered_postings(postings, seq=seq),
            limit=limit, exclude=exclude)
        assert result["candidates"] == _full(
            postings, limit, seq, exclude), trial
        assert result["evaluated"] <= max(1, n_docs)
        assert result["pruned_entries"] >= 0


def test_prunes_union_when_shared_docs_dominate():
    # 10 docs match all 3 terms (score 30); 30k match one (1).
    # Full accumulation visits 30,010 docs; WAND evaluates the
    # 10 shared docs, then the remaining upper bound (1+1+1)
    # cannot reach theta=30 and the scan stops.
    postings = [{}, {}, {}]
    seq = {}
    for i in range(10):
        seq[f"shared{i}"] = i
        for posting in postings:
            posting[f"shared{i}"] = 10
    for t in range(3):
        for i in range(10_000):
            key = f"t{t}d{i}"
            seq[key] = 10 + t * 10_000 + i
            postings[t][key] = 1
    result = exact_or_topk(
        build_ordered_postings(postings, seq=seq), limit=10)
    assert result["candidates"] == _full(postings, 10, seq)
    assert result["evaluated"] == 10
    assert result["entries_total"] == 30_030
    assert result["pruned_entries"] == 30_000


def test_limit_above_union_and_empty_inputs():
    seq = {"a": 0, "b": 1}
    result = exact_or_topk(
        build_ordered_postings([{"a": 1, "b": 2}], seq=seq), limit=10)
    assert result["candidates"] == [("b", 2.0, 1), ("a", 1.0, 1)]
    assert exact_or_topk(build_ordered_postings([], seq={}),
                         limit=5)["candidates"] == []
    assert exact_or_topk(build_ordered_postings([{}, {}], seq={}),
                         limit=5)["evaluated"] == 0


def test_exclude_before_pruning():
    seq = {"a": 0, "b": 1, "c": 2}
    postings = [{"a": 10, "b": 1}, {"a": 10, "c": 1}]
    result = exact_or_topk(
        build_ordered_postings(postings, seq=seq),
        limit=2, exclude={"a"})
    assert result["candidates"] == [("b", 1.0, 1), ("c", 1.0, 1)]


def test_validation():
    seq = {"a": 0}
    for bad_limit in (0, -1, 1.5, True, "3"):
        with pytest.raises(ValueError):
            exact_or_topk(build_ordered_postings([{"a": 1}], seq=seq),
                          limit=bad_limit)
    for bad_score in (-1, float("inf"), float("nan"), True, "1"):
        with pytest.raises(ValueError):
            build_ordered_postings([{"a": bad_score}], seq=seq)
    with pytest.raises(ValueError):  # key missing from seq
        build_ordered_postings([{"a": 1}], seq={})
    with pytest.raises(ValueError):  # non-int seq
        build_ordered_postings([{"a": 1}], seq={"a": 0.5})
