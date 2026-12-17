"""Bounded OR candidate budget: opt-in shadow, default untouched.

Synthetic only; no spent holdout (NFCorpus/FiQA/ArguAna/SQuAD)
is read.  Pins: exactness when the budget covers the union,
bounded scanned/admitted work under disjoint-term explosion,
rarest-first admission, exclude, and validation.
"""
import pytest

from aurix.or_candidate_budget import bounded_or_candidates


def _full_or(postings):
    scores, matched = {}, {}
    for posting in postings:
        for key, score in posting.items():
            scores[key] = scores.get(key, 0.0) + score
            matched[key] = matched.get(key, 0) + 1
    return scores, matched


def test_exact_when_budget_covers_union():
    postings = [{"a": 3, "b": 1, "c": 2},
                {"b": 4, "d": 1},
                {"a": 1, "d": 2, "e": 5}]
    got = bounded_or_candidates(postings, budget=100)
    scores, matched = _full_or(postings)
    assert got["truncated"] is False
    assert got["admitted"] == len(scores) == 5
    assert {k: (s, m) for k, s, m in got["candidates"]} == {
        k: (scores[k], matched[k]) for k in scores}
    assert got["candidates"][0][0] == "b"  # 1+4, highest score


def test_disjoint_explosion_is_bounded():
    # 3 terms x 10k disjoint docs: full OR union = 30k candidates.
    postings = [{f"t{t}-{i}": 1 for i in range(10_000)}
                for t in range(3)]
    got = bounded_or_candidates(postings, budget=500)
    assert got["admitted"] == 500
    assert got["scanned"] == 500  # stops at budget, not 30_000
    assert got["truncated"] is True
    assert got["terms_scanned"] == 1


def test_rarest_term_admitted_first():
    common = {f"c{i}": 9 for i in range(100)}
    rare = {"rare-1": 1, "rare-2": 1}
    got = bounded_or_candidates([common, rare], budget=2)
    assert [k for k, _, _ in got["candidates"]] == ["rare-1", "rare-2"]
    assert got["truncated"] is True


def test_exclude_and_empty():
    got = bounded_or_candidates(
        [{"a": 1, "b": 2}, {}], budget=10, exclude={"b"})
    assert [k for k, _, _ in got["candidates"]] == ["a"]
    assert got["truncated"] is False
    empty = bounded_or_candidates([{}, {}], budget=10)
    assert empty["candidates"] == [] and empty["admitted"] == 0


def test_budget_exactly_union_is_not_truncated():
    got = bounded_or_candidates([{"a": 1}, {"b": 1}], budget=2)
    assert got["admitted"] == 2 and got["truncated"] is False


@pytest.mark.parametrize("budget", [0, -1, 1.5, True, "10", 10**7])
def test_invalid_budget_refused(budget):
    with pytest.raises(ValueError):
        bounded_or_candidates([{"a": 1}], budget=budget)
