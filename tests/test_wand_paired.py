"""Paired WAND vs full OR accumulation on real ContentIndex
postings: identical top-k, evaluated/pruned counts, latency.
Synthetic only; no spent holdout touched, nothing promoted.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.wand_paired import (
    paired_wand_report,
    synthetic_paired_corpus,
)
from aurix.exact_or_topk import build_ordered_postings, exact_or_topk


def _index():
    index = ContentIndex()
    # Ingestion order deliberately reverses canonical order for
    # the equal-score docs b-doc/a-doc (the #180 tie-break).
    index.register("s", "b-doc", title="alfa", body="beta")
    index.register("s", "a-doc", title="alfa", body="beta")
    index.register("s", "c-doc", title="alfa beta", body="gama")
    index.register("s", "d-doc", title="gama", body="alfa")
    for i in range(6):  # "comum" in 6/10 docs: majority term
        index.register("s", f"e{i}", title="comum", body="delta")
    return index


def _search_topk(index, query, limit=10, exclude=()):
    # An OOV term forces the relaxed OR fallback in search().
    hits = index.search(f"{query} zzzoov", limit=limit,
                        exclude=list(exclude) or None)
    return [((h["source"], h["id"]), h["score"]) for h in hits]


@pytest.mark.parametrize("query,exclude", [
    ("alfa beta", ()),
    ("alfa alfa beta", ()),          # duplicate term scores twice
    ("comum alfa", ()),              # majority term capped out
    ("comum", ()),                   # all-majority: rarest kept
    ("alfa beta", (("s", "c-doc"),)),
    ("zzzoov", ()),                  # no present term
])
def test_paired_matches_search_fallback_exactly(query, exclude):
    index = _index()
    before = index.search("alfa beta", limit=10)
    report = paired_wand_report(
        index, [query], limit=10, repeats=3, exclude=exclude)
    row = report["rows"][0]
    assert row["identical"] and report["all_identical"]
    expected = _search_topk(index, query, exclude=exclude)
    assert [(k, s) for k, s, _m in row["full"]["topk"]] == expected
    assert [(k, s) for k, s, _m in row["wand"]["topk"]] == expected
    assert row["full"]["evaluated_docs"] == row["union_docs"]
    assert row["wand"]["evaluated_docs"] + row["wand"]["pruned_docs"] \
        == row["union_docs"]
    assert index.search("alfa beta", limit=10) == before  # read-only


def test_canonical_tie_break_not_ingestion_seq():
    index = _index()
    row = paired_wand_report(index, ["alfa"], repeats=1)["rows"][0]
    keys = [k for k, _s, _m in row["wand"]["topk"]]
    # Equal scores: a-doc before b-doc although b-doc ingested first.
    assert keys.index(("s", "a-doc")) < keys.index(("s", "b-doc"))
    # Feeding WAND ingestion seq instead would diverge from search.
    postings = [{("s", "b-doc"): 10, ("s", "a-doc"): 10}]
    ingestion = exact_or_topk(build_ordered_postings(
        postings, seq={("s", "b-doc"): 0, ("s", "a-doc"): 1}), limit=2)
    assert [k for k, _s, _m in ingestion["candidates"]] == [
        ("s", "b-doc"), ("s", "a-doc")]


def test_synthetic_paired_identity_pruning_and_determinism():
    index, queries = synthetic_paired_corpus(n_docs=3000, n_queries=24)
    report = paired_wand_report(index, queries, limit=10, repeats=3)
    assert report["all_identical"]
    assert report["identical_queries"] == 24
    assert report["wand_evaluated_total"] < report["full_evaluated_total"]
    assert report["wand_pruned_docs_total"] > 0
    assert report["wand_pruned_entries_total"] > 0
    assert report["full_median_ns_total"] > 0
    assert report["wand_median_ns_total"] > 0
    assert report["median_speedup"] is not None
    again = paired_wand_report(index, queries, limit=10, repeats=1)
    strip = lambda r: [  # noqa: E731 - latency fields excluded
        (row["query"], row["union_docs"], row["identical"],
         row["full"]["topk"], row["wand"]["topk"],
         row["wand"]["evaluated_docs"], row["wand"]["pruned_entries"])
        for row in r["rows"]]
    assert strip(report) == strip(again)


def test_flat_scores_prune_little_but_stay_identical():
    index = ContentIndex()
    for i in range(200):
        index.register("s", f"d{i:03d}", title="x", body="alfa")
    row = paired_wand_report(index, ["alfa"], limit=10,
                             repeats=1)["rows"][0]
    assert row["identical"] and row["union_docs"] == 200
    # Every doc ties at theta, so WAND must evaluate them all:
    # pruning is a skew property, correctness is not.
    assert row["wand"]["evaluated_docs"] == 200
    assert row["wand"]["pruned_docs"] == 0


def test_validation():
    index, queries = synthetic_paired_corpus(n_docs=10, n_queries=2)
    for kwargs in ({"limit": 0}, {"limit": 101}, {"limit": True},
                   {"repeats": 0}, {"repeats": 101}):
        with pytest.raises(ValueError):
            paired_wand_report(index, queries, **kwargs)
    with pytest.raises(ValueError):
        paired_wand_report(index, [])
    with pytest.raises(ValueError):
        paired_wand_report(index, [42])
    with pytest.raises(ValueError):
        synthetic_paired_corpus(n_docs=0)
