"""Additive stopword rescue + AZTI-20 reserve shadow: offline.

CI never downloads SQuAD; the real one-shot run is the research
runner against the official dev file
(docs/STOPWORD_ADDITIVE_AZTI20.md).  The unit fixture reproduces
the #173 regression mechanism: a gold document missing one
content term, which substitution (#171) excludes by construction
while the additive variant preserves it in the baseline slots.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.stopword_additive_shadow import (
    evaluate_additive_shadow, in_reserve_sample)
from aurix.evaluation.stopword_shadow import in_sample
from aurix.stopword_additive import (
    rescue_slots, search_stopwords_additive, stopword_additive_audit)
from aurix.stopword_search import search_stopwords

QUERY = "o que e vacina para campanha em posto"


def _index():
    index = ContentIndex()
    # Gold missing the content term "posto": relaxed baseline
    # ranks it first, stripped AND excludes it by construction.
    index.register("s", "gold", title="registro",
                   body="vacina " * 10 + "campanha " * 10)
    for i in range(12):
        index.register("s", f"and{i}", title="registro",
                       body=f"vacina campanha posto ruido{i}")
    # Fillers keep query terms a minority, so the relaxed
    # fallback's majority cap does not drop them.
    for i in range(30):
        index.register("s", f"filler{i}", title="arquivo",
                       body=f"papel{i} pasta{i}")
    return index


def test_substitution_loses_gold_additive_preserves_it():
    index = _index()
    baseline = [h["id"] for h in index.search(QUERY, limit=10)]
    assert baseline[0] == "gold"
    substituted = [h["id"] for h in search_stopwords(
        index, QUERY, limit=10)]
    assert "gold" not in substituted  # the #173 mechanism
    additive = search_stopwords_additive(index, QUERY, limit=10)
    ids = [h["id"] for h in additive]
    assert "gold" in ids
    assert additive[0]["stopword_additive"] is True
    # Baseline top-7 preserved, at most 3 rescue additions.
    assert set(baseline[:7]) <= set(ids)
    origins = [h["candidate_origin"] for h in additive]
    assert origins.count("stopword_rescue") <= 3
    assert len(ids) == 10 and len(set(ids)) == 10


def test_no_rescue_returns_baseline_identical():
    index = _index()
    for query in ("vacina campanha", "o que e", "inexistente total"):
        baseline = [h["id"] for h in index.search(query, limit=10)]
        hits = search_stopwords_additive(index, query, limit=10)
        assert [h["id"] for h in hits] == baseline
        assert all(h["stopword_additive"] is False for h in hits)


def test_slots_and_validation():
    assert [rescue_slots(n) for n in (1, 3, 4, 10, 100)] == \
        [0, 0, 1, 3, 30]
    index = _index()
    with pytest.raises(ValueError):
        search_stopwords_additive(index, QUERY, limit=0)
    with pytest.raises(ValueError):
        search_stopwords_additive(index, " ".join(
            f"t{i}" for i in range(21)))
    audit = stopword_additive_audit(index, QUERY, limit=10)
    assert audit["additive_applied"] is True
    assert audit["rescue_slots"] == 3
    assert "gold" in audit["result_ids"]


def _fixture():
    paragraphs, q = [], 0
    for i in range(40):
        while not in_reserve_sample(f"q{q}"):
            q += 1
        paragraphs.append({
            "context": f"vacina{i} campanha{i} posto{i} registro",
            "qas": [{"id": f"q{q}",
                     "question": f"o que e vacina{i} para "
                                 f"campanha{i} em posto{i}"}]})
        q += 1
        for j in range(12):
            paragraphs.append({
                "context": " ".join([f"vacina{i}"] * 20
                                    + [f"ruido{i}x{j}"]),
                "qas": []})
    return {"data": [{"title": "Fixture", "paragraphs": paragraphs}]}


def test_reserve_shadow_recovers_without_regression():
    result = evaluate_additive_shadow(_fixture())
    assert result["eligible"] == 40
    assert result["rescue_fired"] == 40
    assert result["failing_queries"] == 40
    assert result["failing_shadow_recall_at_10"] == 1.0
    assert result["passing_regressions"] == 0
    assert result["nonrescue_identical"] == result["nonrescue_total"]
    assert result["default_unchanged"] == 40
    assert result["gate_met"] is True
    assert "none" in result["promotion"]


def test_reserve_slice_disjoint_from_spent_slice():
    ids = [f"q{i}" for i in range(5000)]
    assert not any(in_sample(i) and in_reserve_sample(i) for i in ids)
    share = sum(in_reserve_sample(i) for i in ids) / len(ids)
    assert 0.16 < share < 0.24
