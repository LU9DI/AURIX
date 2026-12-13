"""Pre-registered gates for re-rank A/B budget curve (cross-repo OOS)."""
import importlib.util
import json
import pathlib

_ROOT = pathlib.Path(__file__).parent.parent / "research/slotfill"
_spec = importlib.util.spec_from_file_location(
    "rerank_budget_ab", _ROOT / "rerank_budget_ab.py")
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)


def test_thresholds_fixed_before_running():
    assert ab.BUDGETS == (25, 50, 100, 300)
    assert ab.GATE_BUDGETS == (50, 100)
    assert ab.MIN_GAIN_VERIFIED == 2


def test_budget_curve_counts():
    rows = [
        {"old_pos": 32, "new_pos": 14},
        {"old_pos": 70, "new_pos": 57},
        {"old_pos": None, "new_pos": None},
    ]
    curve = ab.budget_curve(rows)
    assert curve["25"] == {"A": 0, "B": 1}
    assert curve["50"] == {"A": 1, "B": 1}
    assert curve["100"] == {"A": 2, "B": 2}
    assert curve["300"] == {"A": 2, "B": 2}


def test_verdict_gates():
    ok = {"50": {"A": 1, "B": 3}, "100": {"A": 2, "B": 4}}
    assert ab.verdict(ok, 100.0, 80.0) == "PASSOU"
    low50 = {"50": {"A": 3, "B": 4}, "100": {"A": 2, "B": 4}}
    assert ab.verdict(low50, 100.0, 80.0) == "FALHOU"
    low100 = {"50": {"A": 1, "B": 3}, "100": {"A": 4, "B": 4}}
    assert ab.verdict(low100, 100.0, 80.0) == "FALHOU"
    assert ab.verdict(ok, 100.0, 100.0) == "FALHOU"
    assert ab.verdict(ok, None, None) == "FALHOU"


def test_recorded_result_matches_verdict_gate():
    path = _ROOT / "results-rerank-budget-ab-2026-12-13.json"
    if not path.exists():
        return
    r = json.loads(path.read_text(encoding="utf-8"))
    assert r["verdict"] == ab.verdict(
        r["curve_verified_at_budget"], r["mean_old"], r["mean_new"])
    assert r["curve_verified_at_budget"] == ab.budget_curve(r["rows"])
    assert not set(r["validation_instance_ids"]) & set(
        r["calibration_instance_ids"])
    assert set(r["by_repo"]) == {"aegis", "hpsi"}
