"""E2E flow smoke: generator+adaptive ranking+eval on synthetic instance."""
import importlib.util
import pathlib


def _load():
    path = (pathlib.Path(__file__).parent.parent / "research" / "slotfill"
            / "rerank_adaptive_e2e.py")
    spec = importlib.util.spec_from_file_location("rerank_adaptive_e2e", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_summarize_and_thresholds():
    mod = _load()
    rows = [{"verified": True, "oracle_calls": 3, "wall_seconds": 1.0},
            {"verified": False, "oracle_calls": 25, "wall_seconds": 3.0}]
    s = mod.summarize(rows)
    assert s == {"n": 2, "verified_at_25": 1, "total_oracle_calls": 28,
                 "median_wall_seconds": 2.0, "total_wall_seconds": 4.0}
    assert mod.THRESHOLDS["budget"] == 25
