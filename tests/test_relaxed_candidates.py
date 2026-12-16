"""Relaxed candidates: AND first, OR fallback only if empty.

Promoted by Lucas (2026-12-16) to the active baseline:
``candidates="relaxed"`` is the default, ranking stays
``current`` (bm25/idf opt-in). Containment: a non-empty AND
result is byte-identical to the historical behaviour and
``candidates="and"`` remains the explicit escape hatch; the
fallback attacks the 47.5% zero-result queries measured on
the BEIR NFCorpus holdout (docs/BEIR_NFCORPUS_HOLDOUT.md).
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.beir import empty_cause, relaxed_report


def _index():
    idx = ContentIndex()
    idx.register("s", "d1", title="vacina", body="vacina prevencao saude")
    idx.register("s", "d2", title="solar", body="energia solar painel")
    idx.register("s", "d3", title="guia", body="guia saude energia")
    idx.register("s", "d4", title="guia", body="guia painel rede")
    return idx


def test_explicit_and_still_returns_empty():
    idx = _index()
    assert idx.search("vacina painel",
                      candidates="and") == []  # never co-occur
    assert idx.search("vacina inexistente",
                      candidates="and") == []  # OOV term
    assert idx.search("vacina painel", ranking="bm25",
                      candidates="and") == []


def test_default_is_relaxed_active_baseline():
    idx = _index()
    # Default == explicit relaxed, for every ranking; ranking
    # default itself is unchanged (current, not bm25).
    for ranking in ("current", "idf", "bm25"):
        assert idx.search("vacina painel", ranking=ranking) == \
            idx.search("vacina painel", ranking=ranking,
                       candidates="relaxed")
    assert idx.search("vacina painel") == \
        idx.search("vacina painel", ranking="current",
                   candidates="relaxed")
    assert {h["id"] for h in idx.search("vacina painel")} == \
        {"d1", "d2", "d4"}
    # Some-OOV is rescued by default; all-OOV stays honestly [].
    assert [h["id"] for h in idx.search("vacina inexistente")] \
        == ["d1"]
    assert idx.search("inexistente outro") == []
    assert idx.search("") == []


def test_relaxed_rescues_no_cooccurrence():
    idx = _index()
    hits = idx.search("vacina painel", candidates="relaxed")
    assert {h["id"] for h in hits} == {"d1", "d2", "d4"}
    hits = idx.search("vacina painel", ranking="bm25",
                      candidates="relaxed")
    assert {h["id"] for h in hits} == {"d1", "d2", "d4"}


def test_relaxed_ignores_oov_terms_but_all_oov_stays_empty():
    idx = _index()
    hits = idx.search("vacina inexistente", candidates="relaxed")
    assert [h["id"] for h in hits] == ["d1"]
    assert idx.search("inexistente outro", candidates="relaxed") == []
    assert idx.search("", candidates="relaxed") == []


def test_relaxed_nonempty_and_is_unchanged_for_every_ranking():
    idx = _index()
    for ranking in ("current", "idf", "bm25"):
        # Non-empty AND: relaxed (and the default) must be
        # byte-identical to explicit AND -- containment.
        assert idx.search("guia painel", ranking=ranking,
                          candidates="relaxed") == idx.search(
                              "guia painel", ranking=ranking,
                              candidates="and")
        assert idx.search("guia painel", ranking=ranking) == \
            idx.search("guia painel", ranking=ranking,
                       candidates="and")


def test_relaxed_drops_majority_terms_from_fallback():
    idx = ContentIndex()
    for i in range(4):
        idx.register("s", f"d{i}", title="comum",
                     body=f"comum termo{i}")
    idx.register("s", "raro", title="raro", body="raro unico")
    # "comum" is in 4/5 docs (majority): fallback must not union
    # the whole index through it; only the rare term contributes.
    hits = idx.search("comum raro inexistente",
                      candidates="relaxed")
    assert [h["id"] for h in hits] == ["raro"]


def test_relaxed_all_majority_uses_rarest_term():
    idx = ContentIndex()
    for i in range(3):
        idx.register("s", f"d{i}", title="comum",
                     body="comum frequente")
    idx.register("s", "d3", title="comum", body="comum")
    hits = idx.search("comum frequente inexistente",
                      candidates="relaxed")
    assert {h["id"] for h in hits} == {"d0", "d1", "d2"}


def test_invalid_candidates_refused():
    idx = _index()
    with pytest.raises(ValueError):
        idx.search("vacina", candidates="or")


def test_empty_cause_strata():
    idx = _index()
    assert empty_cause(idx, "vacina saude") == "nonempty"
    assert empty_cause(idx, "vacina painel") == \
        "empty_no_cooccurrence"
    assert empty_cause(idx, "vacina inexistente") == "empty_some_oov"
    assert empty_cause(idx, "inexistente") == "empty_all_oov"


def test_relaxed_report_shape_and_zero_reduction():
    idx = _index()
    queries = [
        {"id": "q1", "query": "vacina saude", "qrels": {"d1": 2}},
        {"id": "q2", "query": "vacina painel", "qrels": {"d1": 2}},
        {"id": "q3", "query": "inexistente", "qrels": {"d1": 2}},
    ]
    report = relaxed_report(idx, queries)
    assert report["causes"] == {
        "empty_all_oov": 1, "empty_no_cooccurrence": 1,
        "nonempty": 1}
    assert report["bm25_and"]["zero_queries"] == 2
    assert report["relaxed"]["zero_queries"] == 1
    assert report["active"]["zero_queries"] == 1
    assert report["relaxed"]["ndcg10"] > \
        report["bm25_and"]["ndcg10"]
    # P@10 (grade>=1, denominator 10), hand-computed on this
    # fixture: q1 top-10 holds the grade-2 doc (0.1), q2 is
    # rescued with it in top-10 under relaxed only (0.1 vs 0),
    # q3 all-OOV is 0 everywhere. Mean over 3 queries.
    assert report["current_and"]["precision10"] == 0.0333
    assert report["bm25_and"]["precision10"] == 0.0333
    assert report["relaxed"]["precision10"] == 0.0667
    assert report["active"]["precision10"] == 0.0667
    paired = report["vs_bm25_and"]
    assert paired["overall"]["losses"] == 0
    assert all(c["pass"]
               for c in paired["negative_controls"].values())
    assert set(paired["strata"]) == set(report["causes"])
    assert report["promotion_decision"].startswith("maintainer")


def test_vocabulary_report_distinguishes_oov_and_empty():
    idx = _index()
    assert idx.vocabulary_report("vacina saude") == {
        "status": "all_present",
        "terms": ["vacina", "saude"],
        "present_terms": ["vacina", "saude"],
        "oov_terms": [],
        "term_count": 2, "present_count": 2, "oov_count": 0}
    some = idx.vocabulary_report("vacina inexistente vacina")
    assert some["status"] == "some_oov"
    assert some["present_terms"] == ["vacina"]
    assert some["oov_terms"] == ["inexistente"]
    assert some["term_count"] == 2  # duplicates counted once
    all_oov = idx.vocabulary_report("inexistente outro")
    assert all_oov["status"] == "all_oov"
    assert all_oov["present_count"] == 0
    assert all_oov["oov_count"] == 2
    for empty in ("", "   ", "?!..."):
        report = idx.vocabulary_report(empty)
        assert report["status"] == "empty_query"
        assert report["terms"] == [] and report["term_count"] == 0


def test_vocabulary_report_refuses_invalid_type():
    idx = _index()
    for bad in (None, 42, ["vacina"], b"vacina", True):
        with pytest.raises(ValueError):
            idx.vocabulary_report(bad)


def test_all_oov_returns_empty_without_invented_expansion():
    idx = _index()
    # Honest empty: no ranking/candidate mode fabricates results
    # for terms the index has never seen, default included.
    for ranking in ("current", "idf", "bm25"):
        assert idx.search("inexistente outro",
                          ranking=ranking) == []
        assert idx.search("inexistente outro", ranking=ranking,
                          candidates="relaxed") == []
        assert idx.search("inexistente outro", ranking=ranking,
                          candidates="and") == []
    assert idx.vocabulary_report(
        "inexistente outro")["status"] == "all_oov"
    # Explicit AND is still the escape hatch / rollback.
    assert idx.search("vacina painel", candidates="and") == []


def test_suggest_terms_recovers_typo_from_real_vocabulary():
    idx = _index()
    # "vacna" (deletion) and "painell" (insertion) are all-OOV;
    # search stays honestly empty, suggestions name real terms.
    assert idx.search("vacna painell", candidates="relaxed") == []
    suggestions = idx.suggest_terms("vacna painell")
    assert suggestions["vacna"][0] == {
        "term": "vacina", "distance": 1, "document_frequency": 1}
    assert suggestions["painell"][0]["term"] == "painel"
    assert suggestions["painell"][0]["distance"] == 1
    # Applying a suggestion is the caller's explicit choice.
    assert idx.search(suggestions["vacna"][0]["term"])


def test_suggest_terms_omits_present_and_admits_no_close_term():
    idx = _index()
    suggestions = idx.suggest_terms("vacina inexistente")
    assert "vacina" not in suggestions  # present: nothing to fix
    assert suggestions["inexistente"] == []  # no close real term
    assert idx.suggest_terms("vacina saude") == {}
    assert idx.suggest_terms("") == {}


def test_suggest_terms_deterministic_bounded_and_validated():
    idx = _index()
    first = idx.suggest_terms("guiaa energai", limit=2)
    assert first == idx.suggest_terms("guiaa energai", limit=2)
    assert all(len(v) <= 2 for v in first.values())
    assert first["guiaa"][0]["term"] == "guia"
    # Short terms only tolerate distance 1 ("sol" -> "solar" is 2).
    assert idx.suggest_terms("sol") == {"sol": []}
    for bad_limit in (0, 11, True, "3"):
        with pytest.raises(ValueError):
            idx.suggest_terms("vacna", limit=bad_limit)
    with pytest.raises(ValueError):
        idx.suggest_terms(None)
    with pytest.raises(ValueError):
        idx.suggest_terms(" ".join(f"termo{i}" for i in range(21)))
