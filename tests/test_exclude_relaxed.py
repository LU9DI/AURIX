"""Opt-in exclude-before-relaxed: mechanism + pre-registered gate.

Gate frozen before first execution
(docs/EXCLUDE_BEFORE_RELAXED.md): counter Recall@10 delta
>= +0.50 vs post-hoc exclusion on the NEW synthetic fixture,
paired sign test p < 0.01, controls identical, no-rescue
empty, p95 < 80 ms.  Defaults byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.exclude_relaxed import evaluate


def _index():
    idx = ContentIndex()
    terms = [f"t{i}" for i in range(30)]
    idx.register("s", "self", title="arg", body=" ".join(terms))
    idx.register("s", "counter", title="replica",
                 body=" ".join(terms[:15]
                               + [f"c{i}" for i in range(15)]))
    for i in range(20):
        idx.register("s", f"f{i}", title="f",
                     body=f"filler{i} contexto geral")
    return idx, " ".join(terms)


def test_self_only_and_rescued_by_exclude_before_relaxed():
    idx, query = _index()
    # Current procedure: AND={self}, post-hoc removal -> [].
    base = [h for h in idx.search(query) if h["id"] != "self"]
    assert base == []
    hits = idx.search(query, exclude=[("s", "self")])
    assert hits[0]["id"] == "counter"
    assert "self" not in {h["id"] for h in hits}


def test_default_and_and_mode_unchanged():
    idx, query = _index()
    assert [h["id"] for h in idx.search(query)] == ["self"]
    assert idx.search(query, exclude=[]) == idx.search(query)
    assert idx.search(query, candidates="and",
                      exclude=[("s", "self")]) == []


def test_remaining_and_hits_not_relaxed():
    idx, _ = _index()
    idx.register("s", "twin", title="twin", body="alfa beta gama")
    idx.register("s", "other", title="other", body="alfa beta")
    hits = idx.search("alfa beta", exclude=[("s", "twin")])
    assert [h["id"] for h in hits] == ["other"]


def test_exclude_validation():
    idx, query = _index()
    for bad in ("self", [("s",)], [(1, "self")],
                [("s", "x")] * 1001, 42):
        with pytest.raises(ValueError):
            idx.search(query, exclude=bad)


def test_pre_registered_synthetic_gate():
    result = evaluate()
    assert result["baseline_empty"] == result["n_topics"]
    assert result["delta"] >= 0.50
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["control_identical"] == result["n_control"]
    assert result["no_rescue_empty"] == result["n_no_rescue"]
    assert result["exclude_p95_ms"] < 80
