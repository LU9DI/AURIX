"""Skew-measured WAND/OR dispatch shadow: extreme skew takes
WAND and wins, no skew stays on OR, top-k identical either way.
Synthetic only; no spent holdout touched, nothing promoted.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.wand_dispatch import (
    build_dispatch_state,
    dispatch_decision,
    dispatch_report,
    dispatch_search,
    synthetic_flat_corpus,
    synthetic_skew_corpus,
)
from aurix.evaluation.wand_paired import synthetic_paired_corpus


def _search_topk(index, query, limit=10, exclude=()):
    # An OOV term forces the relaxed OR fallback in search().
    hits = index.search(f"{query} zzzoov", limit=limit,
                        exclude=list(exclude) or None)
    return [((h["source"], h["id"]), h["score"]) for h in hits]


def test_extreme_skew_dispatches_wand_and_wins():
    index, queries = synthetic_skew_corpus()
    before = index.search("alfa beta", limit=10)
    report = dispatch_report(index, queries, limit=10, repeats=5)
    row = report["rows"][0]
    assert report["all_identical"] and report["wand_choices"] == 1
    assert row["choice"] == "wand"
    assert row["theta_lb"] == 30 and row["term_maxima"] == [10, 10, 10]
    assert row["ramp_fraction"] < 0.01
    assert row["predicted_cost_ratio"] <= 0.5
    assert row["probe_docs"] <= 3 * 20  # bounded decision probe
    assert row["dispatch_evaluated"] == 10
    assert row["dispatch_pruned_entries"] == 30_000
    assert row["full_evaluated"] == 30_010
    # ~100x locally; 5x leaves CI timing noise ample room.
    assert row["speedup"] > 5
    assert [(k, s) for k, s, _m in row["dispatch_topk"]] == \
        _search_topk(index, queries[0])
    assert index.search("alfa beta", limit=10) == before  # read-only


def test_no_skew_flat_dispatches_or_identical():
    index, queries = synthetic_flat_corpus()
    report = dispatch_report(index, queries, limit=10, repeats=1)
    assert report["all_identical"]
    assert report["identical_queries"] == 48
    assert report["or_choices"] == 48 and report["wand_choices"] == 0
    # OR path evaluates exactly the full union, like always-OR.
    assert report["dispatch_evaluated_total"] == \
        report["full_evaluated_total"]


def test_zipf_paired_corpus_dispatches_or_identical():
    # The #181 regime where always-WAND was 0.24x: dispatch must
    # not repeat that choice on any of the 48 seeded queries.
    index, queries = synthetic_paired_corpus()
    report = dispatch_report(index, queries, limit=10, repeats=1)
    assert report["all_identical"]
    assert report["or_choices"] == 48 and report["wand_choices"] == 0
    assert report["dispatch_evaluated_total"] == \
        report["full_evaluated_total"]


def test_spread_extreme_skew_loses_ramp_dispatches_or():
    # Same scores as the extreme case, but the 10 shared docs
    # are spread through seq order: theta is established only
    # near the end, WAND would evaluate ~everything, so the
    # measured ramp must keep dispatch on OR.
    index = ContentIndex(max_entries=20_000)
    shared_at = {int(i * 1000 + 500) for i in range(10)}
    for i in range(10_010):
        if i in shared_at:
            index.register("s", f"doc{i:05d}",
                           title="alfa beta gama", body="")
        else:
            index.register("s", f"doc{i:05d}", title="",
                           body=("alfa", "beta", "gama")[i % 3])
    report = dispatch_report(
        index, ["alfa beta gama"], limit=10, repeats=1)
    row = report["rows"][0]
    assert report["all_identical"] and row["choice"] == "or"
    assert row["theta_lb"] == 30 and row["ramp_fraction"] > 0.9
    assert row["wand_evaluated"] > 9_000  # the loss being avoided
    assert row["dispatch_evaluated"] == row["full_evaluated"]


def test_interleaved_extreme_prunes_but_dispatches_or():
    # #179 scores/lengths with singles interleaved in seq
    # order: WAND evaluates only the 10 shared docs, yet its
    # pivot advances one document at a time (~10k skip
    # iterations) and loses to OR locally (62ms vs 19.6ms).
    # The sampled iteration estimate must keep dispatch on OR.
    index = ContentIndex(max_entries=40_000)
    for i in range(10):
        index.register("s", f"shared{i:02d}",
                       title="alfa beta gama", body="")
    for i in range(30_000):
        index.register("s", f"single{i:05d}", title="",
                       body=("alfa", "beta", "gama")[i % 3])
    report = dispatch_report(
        index, ["alfa beta gama"], limit=10, repeats=1)
    row = report["rows"][0]
    assert report["all_identical"] and row["choice"] == "or"
    assert row["wand_evaluated"] == 10  # pruning is perfect...
    assert row["predicted_iterations"] > row["entries_total"] // 6
    assert row["dispatch_evaluated"] == row["full_evaluated"]


def test_many_head_skew_interleaved_dispatches_or():
    # 200 shared title docs among 10k interleaved singles:
    # theta establishes early and WAND evaluates <1/5 of the
    # union, but skip iterations still make it slower than OR
    # locally (0.43x), so dispatch stays on OR.
    index = ContentIndex(max_entries=20_000)
    for i in range(10_200):
        if i % 51 == 0:
            index.register("s", f"doc{i:05d}",
                           title="alfa beta gama", body="")
        else:
            index.register("s", f"doc{i:05d}", title="",
                           body=("alfa", "beta", "gama")[i % 3])
    report = dispatch_report(
        index, ["alfa beta gama"], limit=10, repeats=3)
    row = report["rows"][0]
    assert report["all_identical"] and row["choice"] == "or"
    assert row["ramp_fraction"] < 0.1
    assert row["wand_evaluated"] < row["full_evaluated"] // 5
    assert row["dispatch_evaluated"] == row["full_evaluated"]


def test_many_head_skew_clustered_dispatches_wand_and_wins():
    # Same head size clustered by term in seq order: skips jump
    # whole clusters, so WAND is the predicted and actual win.
    index = ContentIndex(max_entries=20_000)
    for i in range(200):
        index.register("s", f"0-shared{i:03d}",
                       title="alfa beta gama", body="")
    for term in ("alfa", "beta", "gama"):
        for i in range(3_334):
            index.register("s", f"{term}-single{i:05d}",
                           title="", body=term)
    report = dispatch_report(
        index, ["alfa beta gama"], limit=10, repeats=3)
    row = report["rows"][0]
    assert report["all_identical"] and row["choice"] == "wand"
    assert row["dispatch_evaluated"] == 200
    assert row["speedup"] > 2


def _small_index():
    index = ContentIndex()
    index.register("s", "b-doc", title="alfa", body="beta")
    index.register("s", "a-doc", title="alfa", body="beta")
    index.register("s", "c-doc", title="alfa beta", body="gama")
    index.register("s", "d-doc", title="gama", body="alfa")
    for i in range(6):  # "comum" in 6/10 docs: majority term
        index.register("s", f"e{i}", title="comum", body="delta")
    return index


@pytest.mark.parametrize("query,exclude,reason", [
    ("alfa beta", (), "small_union"),
    ("alfa alfa beta", (), "small_union"),   # duplicate term
    ("comum alfa", (), "single_term"),       # majority capped out
    ("comum", (), "single_term"),            # all-majority rarest
    ("alfa beta", (("s", "c-doc"),), "small_union"),
    ("zzzoov", (), "empty"),
])
def test_small_and_edge_queries_stay_or_and_match_search(
        query, exclude, reason):
    index = _small_index()
    state = build_dispatch_state(index)
    decision = dispatch_decision(state, query, exclude=exclude)
    assert decision["choice"] == "or"
    assert decision["reason"] == reason
    result = dispatch_search(state, query, exclude=exclude)
    assert [(k, s) for k, s, _m in result["topk"]] == \
        _search_topk(index, query, exclude=exclude)


def test_exclude_top_docs_still_identical_on_wand_path():
    index, queries = synthetic_skew_corpus()
    state = build_dispatch_state(index)
    exclude = tuple(("synthetic", f"alfa-single{i:05d}")
                    for i in range(100))
    result = dispatch_search(state, queries[0], exclude=exclude)
    assert result["path"] == "wand"
    assert [(k, s) for k, s, _m in result["topk"]] == \
        _search_topk(index, queries[0], exclude=exclude)
    # Excluding half the head collapses theta to the single
    # score: nothing prunes, dispatch falls back to OR, still
    # identical.
    exclude = tuple(("synthetic", f"0-shared{i:02d}")
                    for i in range(5))
    result = dispatch_search(state, queries[0], exclude=exclude)
    assert result["path"] == "or"
    assert [(k, s) for k, s, _m in result["topk"]] == \
        _search_topk(index, queries[0], exclude=exclude)


def test_validation():
    index, queries = synthetic_flat_corpus(n_docs=10, n_queries=2)
    state = build_dispatch_state(index)
    for kwargs in ({"limit": 0}, {"limit": 101}, {"limit": True}):
        with pytest.raises(ValueError):
            dispatch_decision(state, queries[0], **kwargs)
    with pytest.raises(ValueError):
        dispatch_decision(state, 42)
    for kwargs in ({"repeats": 0}, {"repeats": 101}):
        with pytest.raises(ValueError):
            dispatch_report(index, queries, **kwargs)
    with pytest.raises(ValueError):
        dispatch_report(index, [])
    with pytest.raises(ValueError):
        synthetic_flat_corpus(n_docs=0)
