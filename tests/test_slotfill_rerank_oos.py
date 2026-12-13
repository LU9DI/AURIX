"""Pre-registered gates for out-of-sample score-band re-rank validation."""
import importlib.util
import json
import pathlib

_ROOT = pathlib.Path(__file__).parent.parent / "research/slotfill"
_spec = importlib.util.spec_from_file_location(
    "rerank_oos", _ROOT / "rerank_score_bands_oos.py")
oos = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(oos)


def test_thresholds_fixed_before_running():
    assert oos.MIN_MEAN_IMPROVEMENT == 0.10
    assert oos.MIN_N_CORRECT == 2
    assert oos.THRESHOLDS["budget_candidates"] == 300


def test_verdict_gates():
    assert oos.verdict(2, 100.0, 90.0) == "PASSOU"
    assert oos.verdict(2, 100.0, 90.1) == "FALHOU"
    assert oos.verdict(3, 100.0, 110.0) == "FALHOU"
    assert oos.verdict(1, 100.0, 10.0) == "INCONCLUSIVO"
    assert oos.verdict(0, None, None) == "INCONCLUSIVO"


def test_validation_pool_disjoint_from_in_sample():
    in_sample, validation = oos.pools()
    assert len(in_sample) == 6
    assert validation
    assert not {i.instance_id for i in validation} & set(in_sample)


def test_recorded_result_matches_verdict_gate():
    path = _ROOT / "results-rerank-score-bands-oos-2026-12-13.json"
    if not path.exists():
        return
    r = json.loads(path.read_text(encoding="utf-8"))
    assert r["verdict"] == oos.verdict(
        r["n_correct"], r["mean_old"], r["mean_new"])
    assert r["n_correct"] == len(r["rows"])
    assert not set(r["validation_instance_ids"]) & set(
        r["in_sample_instance_ids"])
