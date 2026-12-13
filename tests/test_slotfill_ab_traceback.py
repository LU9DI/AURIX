"""Pre-registered thresholds for the traceback-fallback A/B experiment."""
import importlib.util
import pathlib

_PATH = (
    pathlib.Path(__file__).parent.parent
    / "research/slotfill/ab_traceback_fallback.py"
)
_spec = importlib.util.spec_from_file_location("ab_traceback", _PATH)
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)


def test_thresholds_fixed_before_running():
    assert ab.BUDGET == 300
    assert ab.THRESHOLDS["infra_fail_if_empty_without_reason_fraction_gt"] == 0.5
    assert ab.THRESHOLDS["reject_fallback_if_b_verified_lt_a_verified_plus"] == 2


def test_verdict_gates():
    # Infra >50% stops/fails even with a large gain.
    assert ab.verdict(0.51, 0, 6) == "FALHOU"
    # B < A+2 rejects the fallback.
    assert ab.verdict(0.0, 2, 3) == "FALHOU"
    assert ab.verdict(0.5, 1, 3) == "PASSOU"
    assert ab.verdict(0.0, 0, 2) == "PASSOU"


def test_rerank_score_bands_verdict():
    import glob
    import json
    import pathlib
    root = pathlib.Path(__file__).parent.parent / "research/slotfill"
    spec = importlib.util.spec_from_file_location(
        "rerank", root / "rerank_score_bands.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    f = sorted(glob.glob(str(root / "results-ab-traceback-fallback-*.json")))[-1]
    r = m.evaluate(json.load(open(f)))
    assert r["mean_new"] < r["mean_old"] and r["verdict"] in ("PASSOU", "FALHOU")
