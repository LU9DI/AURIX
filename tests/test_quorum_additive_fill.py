"""Additive baseline fill: opt-in lever, pre-registered dev gate.

Threshold frozen in docs/QUORUM_ADDITIVE_FILL_DEV.md before
measuring on spent slices 2+3; slice 4 untouched, promotion
blocked without real consented corpus + sealed qrels.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.quorum_additive_fill import (
    THRESHOLD, evaluate_additive_fill_dev)
from aurix.quorum_search import search_quorum


def _index():
    idx = ContentIndex()
    for i in range(50):
        idx.register("s", f"filler-{i}", title=f"geral{i}",
                     body=f"contexto geral registro item{i}")
    for j in range(12):
        idx.register("s", f"repeater-{j}", title=f"repete{j}",
                     body=" ".join(["vacina"] * 20 + [f"ruido{j}"]))
    for j in range(5):
        idx.register("s", f"target-{j}", title=f"alvo{j}",
                     body=f"vacina campanha detalhe{j}")
    idx.register("s", "singleton", title="solo",
                 body="posto isolado")
    return idx


def test_additive_fill_completes_with_baseline_no_dupes():
    idx = _index()
    query = "vacina campanha posto ausente"
    base = [h["id"] for h in idx.search(query, limit=10)]
    current = search_quorum(idx, query, limit=10)
    assert [h["id"] for h in current] == [f"target-{j}"
                                          for j in range(5)]
    assert all("baseline_fill" not in h for h in current)
    hits = search_quorum(idx, query, limit=10,
                         fill_with_baseline=True)
    ids = [h["id"] for h in hits]
    assert ids[:5] == [f"target-{j}" for j in range(5)]
    assert len(ids) == 10 and len(set(ids)) == 10
    assert ids[5:] == [i for i in base if i not in ids[:5]][:5]
    assert [h["baseline_fill"] for h in hits] == [False] * 5 + [True] * 5
    assert all(h["quorum_applied"] for h in hits)
    # Default search untouched.
    assert [h["id"] for h in idx.search(query, limit=10)] == base


def test_additive_fill_no_quorum_and_validation():
    idx = _index()
    hits = search_quorum(idx, "vacina campanha", limit=10,
                         fill_with_baseline=True)
    assert [h["id"] for h in hits] == [
        h["id"] for h in idx.search("vacina campanha", limit=10)]
    assert all(not h["quorum_applied"] for h in hits)
    with pytest.raises(ValueError):
        search_quorum(idx, "vacina", fill_with_baseline=1)


def test_evaluate_dev_synthetic_blocked_promotion():
    data = {"data": [{"title": "T", "paragraphs": [
        {"context": "alpha beta gamma delta",
         "qas": [{"id": "q1", "question": "alpha beta gamma?",
                  "answers": [{"text": "alpha"}]}]},
        {"context": "alpha beta epsilon zeta",
         "qas": [{"id": "q2", "question": "alpha beta epsilon?",
                  "answers": [{"text": "alpha"}]}]},
    ]}]}
    out = evaluate_additive_fill_dev(data)
    assert out["dev_slices"] == [2, 3]
    assert out["threshold_preregistered"] == THRESHOLD
    assert out["verdict"] in ("dev_pass", "dev_negative")
    assert out["promotion"] == "blocked"
    assert any("sealed qrels" in b for b in out["promotion_blockers"])
    assert any("consent_basis" in b for b in out["promotion_blockers"])
