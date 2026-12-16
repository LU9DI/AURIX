"""Ranking alternatives: candidate relaxation measured, not promoted.

Fixtures are tiny hand-written corpora; they pin mechanics, not
quality. The real NFCorpus holdout numbers live in
docs/RANKING_ALTERNATIVES_HOLDOUT.md and the dataset is never
vendored into this repository.
"""

import pytest

from aurix.evaluation.ranking_alternatives import (
    VARIANTS,
    AlternativeIndex,
    dedup_collapsed_metrics,
    evaluate_variants,
    paired_bootstrap,
    pooling,
    stem_lite,
    zero_diagnosis,
)

ENTRIES = [
    {"id": "d1", "title": "vacina guia",
     "body": "vacina prevencao saude vacina"},
    {"id": "d2", "title": "solar guia",
     "body": "energia solar painel rede"},
    {"id": "d3", "title": "saude publica",
     "body": "saude prevencao hospital clinica"},
    {"id": "d4", "title": "vacina guia",
     "body": "vacina prevencao saude vacina"},
]
QUERIES = [
    {"query": "vacina saude", "qrels": {"d1": 2, "d3": 1, "d4": 2}},
    {"query": "vacina inexistente", "qrels": {"d1": 2}},
    {"query": "energia solar", "qrels": {"d2": 2}},
]


def test_and_baseline_matches_content_index():
    from aurix.content_index import ContentIndex

    product = ContentIndex()
    for entry in ENTRIES:
        product.register("fixture", entry["id"],
                         title=entry["title"], body=entry["body"])
    alternative = AlternativeIndex(ENTRIES)
    for ranking in ("current", "idf", "bm25"):
        expected = [hit["id"] for hit in product.search(
            "vacina saude", limit=100, ranking=ranking)]
        assert alternative.search(
            "vacina saude", mode="and", ranking=ranking,
            dedup_terms=False) == expected


def test_or_recovers_what_and_misses():
    index = AlternativeIndex(ENTRIES)
    assert index.search("vacina inexistente", mode="and") == []
    assert "d1" in index.search("vacina inexistente", mode="or",
                                 ranking="bm25")


def test_progressive_tier_keeps_exact_matches_first():
    index = AlternativeIndex(ENTRIES)
    ranked = index.search("vacina saude", mode="progressive_tier",
                          ranking="bm25")
    # d1/d4 match both terms, d3 only "saude": exact tier first.
    assert set(ranked[:2]) == {"d1", "d4"}
    assert ranked[2] == "d3"
    assert index.search("vacina inexistente",
                        mode="progressive_tier",
                        ranking="current")


def test_progressive_until10_relaxes_only_as_needed():
    index = AlternativeIndex(ENTRIES)
    assert index.search("energia solar",
                        mode="progressive_until10",
                        ranking="bm25") == ["d2"]
    assert index.search("vacina inexistente",
                        mode="progressive_until10",
                        ranking="bm25")


def test_fallbacks_and_partial_modes():
    index = AlternativeIndex(ENTRIES)
    assert index.search("vacina inexistente",
                        mode="fallback_or", ranking="bm25")
    assert index.search("vacina inexistente",
                        mode="drop_oov_and", ranking="bm25")
    assert index.search("vacina saude hospital",
                        mode="partial_n-1", ranking="bm25")
    assert index.search("vacina saude hospital",
                        mode="partial_2", ranking="bm25")


def test_stopwords_and_stem_lite():
    index = AlternativeIndex(ENTRIES)
    assert index.search("what is vacina", mode="and",
                        ranking="bm25", stopwords=True)
    assert stem_lite("vacinas") == "vacina"
    assert stem_lite("running") == "runn"
    stemmed = AlternativeIndex(ENTRIES, transform=stem_lite)
    assert stemmed.search("vacinas", mode="or", ranking="bm25",
                          stem=True)


def test_invalid_inputs_fail_closed():
    index = AlternativeIndex(ENTRIES)
    with pytest.raises(ValueError):
        index.search("vacina", mode="xor")
    with pytest.raises(ValueError):
        index.search("vacina", ranking="magic")
    with pytest.raises(ValueError):
        AlternativeIndex([])
    with pytest.raises(ValueError):
        AlternativeIndex(ENTRIES + [ENTRIES[0]])


def test_evaluate_variants_reports_without_promoting():
    out = evaluate_variants(
        ENTRIES, QUERIES,
        variants={name: VARIANTS[name] for name in (
            "and_current", "and_bm25", "or_bm25",
            "progressive_tier_bm25")},
        resamples=200)
    assert out["promotion_decision"] == "maintainer (not automatic)"
    assert out["variants"]["and_current"]["zero_queries"] == 1
    assert out["variants"]["or_bm25"]["zero_queries"] == 0
    paired = out["paired_vs"]["and_current"]["or_bm25"]
    assert paired["wins"] + paired["losses"] + paired["ties"] == 3
    assert out["zero_diagnosis"]["empty_and_queries"] == 1
    assert out["pooling_all_variants_top10"]["empty_pools"] == 0


def test_paired_bootstrap_deterministic():
    first = paired_bootstrap([0.5, 0.0, 1.0], [0.0, 0.0, 0.5],
                             resamples=200)
    second = paired_bootstrap([0.5, 0.0, 1.0], [0.0, 0.0, 0.5],
                              resamples=200)
    assert first == second
    assert first["delta"] == pytest.approx(1 / 3, abs=1e-4)
    with pytest.raises(ValueError):
        paired_bootstrap([0.1], [0.1, 0.2])


def test_pooling_and_dedup_sensitivity():
    ranked = {"a": [["d1", "d3"], ["d2"]],
              "b": [["d4", "d1"], ["d2"]]}
    queries = QUERIES[:1] + QUERIES[2:]
    report = pooling(ranked, queries)
    assert report["mean_pool_size"] == 2.0
    assert report["unique_contributions"] == {"a": 1, "b": 1}
    dedup = dedup_collapsed_metrics(
        ENTRIES, [["d1", "d4", "d3"]], QUERIES[:1])
    assert dedup["documents"] == 4
    assert dedup["unique_signatures"] == 3
    diagnosis = zero_diagnosis(AlternativeIndex(ENTRIES), QUERIES)
    assert diagnosis["causes"] == {"has_oov_token": 1}
