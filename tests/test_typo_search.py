"""Opt-in typo correction: mechanism + pre-registered gate.

Gate frozen before first execution (docs/TYPO_CORRECTION.md):
typo Recall@10 delta >= +0.50 vs relaxed baseline on the NEW
synthetic fixture, paired sign test p < 0.01, correct queries
identical, nonsense stays empty, p95 < 80 ms.  Defaults must
stay byte-identical.
"""

from aurix.content_index import ContentIndex
from aurix.evaluation.typo import evaluate
from aurix.typo_search import corrections_for, search_typo_corrected


def _index():
    idx = ContentIndex()
    idx.register("s", "a", title="vacina campanha",
                 body="vacina campanha saude publica")
    idx.register("s", "b", title="solar painel",
                 body="energia solar painel rede")
    idx.register("s", "c", title="casa grande",
                 body="casa grande quintal")
    idx.register("s", "d", title="cama grande",
                 body="cama grande quarto")
    return idx


def test_all_oov_typo_is_rescued_with_audit_trail():
    idx = _index()
    assert idx.search("vacna") == []  # all-OOV baseline
    hits = search_typo_corrected(idx, "vacna")
    assert [h["id"] for h in hits] == ["a"]
    assert hits[0]["typo_corrected"] is True
    assert hits[0]["corrections"] == {"vacna": "vacina"}
    assert hits[0]["corrected_query"] == "vacina"


def test_working_query_is_never_rewritten():
    idx = _index()
    base = idx.search("vacina")
    hits = search_typo_corrected(idx, "vacina")
    assert [{k: v for k, v in h.items()
             if k not in ("typo_corrected", "corrections")}
            for h in hits] == base
    assert all(h["typo_corrected"] is False for h in hits)


def test_ambiguous_typo_is_not_guessed():
    idx = _index()
    # "caza" is distance 1 from both "casa" and "cama".
    assert corrections_for(idx, "caza") == {}
    assert search_typo_corrected(idx, "caza") == []


def test_nonsense_and_default_stay_empty_and_unchanged():
    idx = _index()
    before = idx.search("vacina campanha")
    assert search_typo_corrected(idx, "zxqwvbnm") == []
    assert search_typo_corrected(idx, "") == []
    assert idx.search("vacina campanha") == before
    assert idx.search("vacna") == []  # default never corrects


def test_preregistered_gate_on_synthetic_fixture():
    result = evaluate()
    assert result["n_typo"] == 40
    # Typo queries are all-OOV: baseline empty by construction.
    assert result["baseline_typo_recall_at_10"] == 0.0
    assert result["delta"] >= 0.50
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["correct_identical"] == result["n_correct"]
    assert result["nonsense_rescued"] == 0
    assert result["corrected_p95_ms"] < 80
