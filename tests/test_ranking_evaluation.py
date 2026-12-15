"""Held-out ranking eval: labelled synthetic corpus (see
aurix/evaluation/ranking.py). Measured 2026-12-15, seed 20261215,
360 docs / 48 queries: current top1 48/48 MRR 1.000 nDCG@10
0.8938; idf top1 48/48 MRR 1.000 nDCG@10 0.8922 (0 wins, 2
losses, 46 ties). Across seeds 7/99/1234 idf nDCG@10 deltas were
-0.0043/+0.0015/-0.0017: neutral-to-slightly-worse outside the
rare-term-biased fixture. Conclusion recorded, not acted on:
idf stays opt-in, default unchanged, pending a real corpus and
the maintainer's ordering decision."""

from aurix.evaluation.ranking import build_corpus, evaluate


def test_ranking_heldout_synthetic_measured():
    idx, queries = build_corpus()
    assert len(idx) == 360 and len(queries) == 48
    assert evaluate(idx, queries) == {
        "current": {"top1_grade2": 48, "mrr": 1.0,
                    "ndcg10": 0.8938, "queries": 48},
        "idf": {"top1_grade2": 48, "mrr": 1.0,
                "ndcg10": 0.8922, "queries": 48},
        "idf_vs_current_ndcg10": {"wins": 0, "losses": 2,
                                  "ties": 46}}


def test_ranking_heldout_invariants_and_seed_stability():
    for seed in (20261215, 7, 99, 1234):
        idx, queries = build_corpus(seed=seed)
        # Deterministic rebuild; same set, default == current.
        idx2, _ = build_corpus(seed=seed)
        q = queries[0]["query"]
        assert idx.search(q) == idx2.search(q)
        assert idx.search(q) == idx.search(q, ranking="current")
        assert {h["id"] for h in idx.search(q, limit=100)} == \
            {h["id"] for h in idx.search(q, limit=100,
                                         ranking="idf")}
        result = evaluate(idx, queries)
        # No seed shows an idf gain worth flipping the default for.
        assert result["idf"]["ndcg10"] - \
            result["current"]["ndcg10"] <= 0.01
        assert result["idf"]["top1_grade2"] == \
            result["current"]["top1_grade2"]
