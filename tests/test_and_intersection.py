"""Exact AND intersection shadow: equivalence, selector, search."""

import random

import pytest

from aurix.and_intersection import choose_strategy, intersect_postings
from aurix.content_index import ContentIndex


def _naive(postings, exclude=()):
    if not postings:
        return frozenset()
    keys = set(postings[0])
    for posting in postings[1:]:
        keys &= set(posting)
    return frozenset(keys) - frozenset(exclude)


def test_strategies_agree_randomised():
    rng = random.Random(20261217)
    for _ in range(300):
        universe = [("s", f"doc{i}") for i in range(rng.randint(1, 60))]
        postings = []
        for _ in range(rng.randint(0, 5)):
            postings.append({k: rng.randint(1, 30) for k in universe
                             if rng.random() < rng.choice(
                                 (0.05, 0.3, 0.9))})
        if postings and rng.random() < 0.3:
            postings.append(postings[0])  # duplicate query term
        exclude = rng.sample(universe, k=min(3, len(universe)))
        expected = _naive(postings, exclude)
        for strategy in ("adaptive", "probe", "set"):
            got = intersect_postings(
                postings, strategy=strategy, exclude=exclude)
            assert got["keys"] == expected, strategy


def test_skew_probe_bounded_work():
    common = {("s", f"doc{i:05d}"): 1 for i in range(30000)}
    rare = {("s", f"doc{i:05d}"): 1 for i in range(100)}
    postings = [rare, common, dict(common)]
    assert choose_strategy(postings) == "probe"
    got = intersect_postings(postings)
    assert got["strategy"] == "probe"
    assert got["keys"] == frozenset(rare)
    assert got["lookups"] <= 100 * 2
    assert got["entries_materialised"] == 0
    paired = intersect_postings(postings, strategy="set")
    assert paired["keys"] == got["keys"]
    # set(min) + set(p) per occurrence: 100 + 100+30000+30000.
    assert paired["entries_materialised"] == 60200


def test_flat_shape_keeps_set_arm():
    flat = [{("s", f"doc{i}"): 1 for i in range(5000)}
            for _ in range(3)]
    assert choose_strategy(flat) == "set"
    got = intersect_postings(flat)
    assert got["strategy"] == "set"
    assert len(got["keys"]) == 5000
    assert got["lookups"] == 0


def test_empty_and_single_posting_materialise_nothing():
    big = {("s", f"doc{i}"): 1 for i in range(30000)}
    got = intersect_postings([big, {}])
    assert got["keys"] == frozenset()
    assert got["entries_materialised"] == 0
    assert got["lookups"] == 0
    # Duplicate term: one unique posting, exclude honoured.
    got = intersect_postings([big, big], exclude=[("s", "doc7")])
    assert got["unique_terms"] == 1
    assert len(got["keys"]) == 29999
    assert ("s", "doc7") not in got["keys"]
    assert intersect_postings([])["keys"] == frozenset()


def test_short_circuit_lookups():
    # Rarest-first others: a miss in the second-smallest posting
    # must not pay a lookup in the largest one.
    small = {("s", f"doc{i}"): 1 for i in range(10)}
    mid = {("s", f"doc{i}"): 1 for i in range(5, 15)}
    big = {("s", f"doc{i}"): 1 for i in range(30000)}
    got = intersect_postings([big, small, mid], strategy="probe")
    assert got["keys"] == frozenset(("s", f"doc{i}") for i in range(5, 10))
    assert got["lookups"] == 10 + 5  # 10 vs mid, 5 survivors vs big


def test_validation():
    with pytest.raises(ValueError):
        intersect_postings([{"a": 1}], strategy="galloping")


def _index():
    index = ContentIndex()
    index.register("s", "d1", title="alpha beta", body="gamma")
    index.register("s", "d2", title="alpha", body="beta gamma")
    index.register("s", "d3", title="beta", body="gamma delta")
    index.register("s", "d4", title="alpha beta gamma", body="")
    return index


def _postings(index):
    postings = {}
    for entry in index.entries():
        key = (entry["source"], entry["id"])
        for token in entry["title"].split():
            postings.setdefault(token, {})[key] = \
                postings.setdefault(token, {}).get(key, 0) + 10
        for token in entry["body"].split():
            postings.setdefault(token, {})[key] = \
                postings.setdefault(token, {}).get(key, 0) + 1
    return postings


def test_cross_check_against_search_and_path():
    index = _index()
    postings = _postings(index)
    for query, exclude in (
            ("alpha beta", ()),
            ("alpha beta gamma", ()),
            ("alpha alpha beta", ()),  # duplicate term
            ("alpha delta", ()),  # empty AND
            ("alpha beta", (("s", "d1"),))):
        terms = query.split()
        got = intersect_postings(
            [postings.get(t, {}) for t in terms], exclude=exclude)
        hits = index.search(query, candidates="and", limit=100,
                            exclude=list(exclude) or None)
        assert got["keys"] == frozenset(
            (h["source"], h["id"]) for h in hits), query
