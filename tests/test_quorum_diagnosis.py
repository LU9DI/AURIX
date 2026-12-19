from aurix.evaluation.quorum_diagnosis import (
    classify_fired_records, evaluate_relaxed_margin_dev)


def _rec(delta, candidates):
    return {"delta": delta, "quorum_candidate_count": candidates}


def test_classify_pruning_vs_ordering():
    records = [_rec(-1, 1), _rec(-1, 2), _rec(-1, 25),
               _rec(1, 1), _rec(0, 3)]
    out = classify_fired_records(records)
    assert out["losses_pruning"] == 2
    assert out["losses_ordering_or_pruning"] == 1
    assert out["verdict"] == "pruning"


def test_relaxed_margin_dev_synthetic():
    data = {"data": [{"title": "T", "paragraphs": [
        {"context": "alpha beta gamma delta",
         "qas": [{"id": "q1", "question": "alpha beta gamma?",
                  "answers": [{"text": "alpha"}]}]},
        {"context": "alpha beta epsilon zeta",
         "qas": [{"id": "q2", "question": "alpha beta epsilon?",
                  "answers": [{"text": "alpha"}]}]},
    ]}]}
    out = evaluate_relaxed_margin_dev(data)
    assert out["dev_slices"] == [2, 3]
    assert out["promotion"] == "blocked"
    assert any("sealed qrels" in b for b in out["promotion_blockers"])
    assert any("consent_basis" in b for b in out["promotion_blockers"])
