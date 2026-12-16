"""Held-out ranking eval: labelled synthetic corpus (see
aurix/evaluation/ranking.py). Measured 2026-12-15, seed 20261215,
360 docs / 48 queries: current top1 48/48 MRR 1.000 nDCG@10
0.8938; idf top1 48/48 MRR 1.000 nDCG@10 0.8922 (0 wins, 2
losses, 46 ties). Across seeds 7/99/1234 idf nDCG@10 deltas were
-0.0043/+0.0015/-0.0017: neutral-to-slightly-worse outside the
rare-term-biased fixture. Conclusion recorded, not acted on:
idf stays opt-in, default unchanged, pending a real corpus and
the maintainer's ordering decision."""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.ranking import build_corpus, evaluate


def test_ranking_heldout_synthetic_measured():
    idx, queries = build_corpus()
    assert len(idx) == 360 and len(queries) == 48
    result = evaluate(idx, queries)
    # Pre-existing measurements unchanged by the bm25 candidate.
    # Graded qrels: relevance threshold stays grade 2, so the
    # recorded measurements do not move.
    assert result["relevance_threshold"] == 2
    assert result["current"] == {"top1_grade2": 48,
                                 "top1_relevant": 48, "mrr": 1.0,
                                 "ndcg10": 0.8938, "queries": 48}
    assert result["idf"] == {"top1_grade2": 48,
                             "top1_relevant": 48, "mrr": 1.0,
                             "ndcg10": 0.8922, "queries": 48}
    assert result["idf_vs_current_ndcg10"] == {
        "wins": 0, "losses": 2, "ties": 46}
    # bm25 measured on the same synthetic corpus/queries; no
    # exact value asserted here -- synthetic is not promotion
    # evidence, and pinning it would invite fixture tuning.
    assert result["bm25"]["queries"] == 48
    assert 0.0 <= result["bm25"]["ndcg10"] <= 1.0
    vs = result["bm25_vs_current_ndcg10"]
    assert vs["wins"] + vs["losses"] + vs["ties"] == 48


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


def test_bm25_length_normalisation_beats_raw_repetition():
    """Regression: current ranks a long repetitive doc first on
    raw counts; bm25 (tf saturation + length norm) must rank the
    short focused doc first. Same result set; default unchanged."""
    idx = ContentIndex()
    idx.register("s", "short", title="alfa", body="alfa beta")
    idx.register("s", "long", title="alfa beta",
                 body=" ".join(["alfa beta"] * 20
                               + ["enchimento"] * 160))
    for i in range(20):
        idx.register("s", f"filler-{i}", title="outro tema",
                     body="conteudo diverso sem os termos buscados")
    current = idx.search("alfa beta")
    bm25 = idx.search("alfa beta", ranking="bm25")
    assert current[0]["id"] == "long"
    assert bm25[0]["id"] == "short"
    assert {h["id"] for h in current} == {h["id"] for h in bm25}
    assert idx.search("alfa beta") == current  # default intact
    with pytest.raises(ValueError):
        idx.search("alfa beta", ranking="bm25x")


def test_bm25_same_result_set_on_synthetic_corpus():
    idx, queries = build_corpus()
    for q in queries[:6]:
        assert {h["id"] for h in idx.search(q["query"], limit=100)} == \
            {h["id"] for h in idx.search(q["query"], limit=100,
                                         ranking="bm25")}
