"""Pre-registered gate + exact arm positions for depth held-out pool."""
import importlib.util
import pathlib
import sys

_ROOT = pathlib.Path(__file__).parent.parent / "research" / "slotfill"
_spec = importlib.util.spec_from_file_location(
    "rerank_depth_heldout", _ROOT / "rerank_depth_heldout.py")
_mod = importlib.util.module_from_spec(_spec)
sys.modules["rerank_depth_heldout"] = _mod
_spec.loader.exec_module(_mod)


def test_gate_fixed_before_running():
    assert _mod.THRESHOLDS["primary_depth_cap"] == 2
    assert _mod.THRESHOLDS["fixed_before_running"] == "2026-12-13"
    base = {"capped_mean_position": 100.0, "verified_at_25": 3,
            "verified_at_100": 10}
    better = {"capped_mean_position": 90.0, "verified_at_25": 3,
              "verified_at_100": 10}
    assert _mod.verdict(base, better) == "PASSOU"
    for miss in ({"capped_mean_position": 100.0},
                 {"verified_at_25": 2}, {"verified_at_100": 9}):
        assert _mod.verdict(base, {**better, **miss}) == "FALHOU"


def test_arm_position_pool_continuation_censored():
    scores = [10.0, 10.0, 5.0, 10.0]
    labels = [False, False, True, False]
    # depth1 head: idx0 (band10), idx2 (band5) -> correct at 2.
    assert _mod.arm_position(scores, labels, 3, 1) == 2
    # Correct beyond pool: continuation keeps default position.
    assert _mod.arm_position(scores, [False] * 4, 130, 2) == 130
    # Never verified within budget: censored.
    assert _mod.arm_position(scores, [False] * 4, None, 2) == 301
    summary = _mod.summarize([2, 130, 301])
    assert summary["verified_at_25"] == 1
    assert summary["verified_at_300"] == 2


def test_recorded_result_matches_gate_and_evidence():
    import json

    from aurix.evaluation.experimental_rerank import EVIDENCE

    report = json.loads(
        (_ROOT / "results-rerank-depth-heldout-2026-12-13.json")
        .read_text(encoding="utf-8"))
    assert report["thresholds"] == _mod.THRESHOLDS
    assert report["verdict_primary_depth_2"] == "FALHOU"
    summaries = report["summaries"]
    assert _mod.verdict(summaries["default"],
                        summaries["depth_2"]) == "FALHOU"
    # Continuation preserves coverage at full budget for every depth.
    for arm in ("depth_1", "depth_2", "depth_3", "depth_0"):
        assert (summaries[arm]["verified_at_300"]
                == summaries["default"]["verified_at_300"] == 16)
    held = EVIDENCE["heldout_history_depth_2"]
    assert held["gate_verdict"] == "FALHOU"
    assert held["verified_at_25"] < held["default_verified_at_25"]
