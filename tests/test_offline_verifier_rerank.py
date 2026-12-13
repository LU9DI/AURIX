import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location(
    "ev", pathlib.Path(__file__).parent.parent / "research/offline-verifier-rerank/evaluate.py"
)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def rec(pool, correct, scores, cost=1):
    return {"pool": pool, "correct": correct, "scores": scores, "cost": cost}


def test_gain_adopted_only_with_ci_and_no_pool_regression():
    r = ev.evaluate([rec("real", [False, True], [0, 1])] * 40)
    assert r["gain"] == 1 and r["adopt"]
    r = ev.evaluate([rec("real", [True, False], [0, 1])] * 40)
    assert r["gain"] == -1 and not r["adopt"]
    r = ev.evaluate([rec("a", [False, True], [0, 1])] * 40 + [rec("b", [True, False], [0, 1])] * 5)
    assert not r["adopt"]  # pool b regresses
    assert not ev.evaluate([rec("a", [False, True], [0, 1], cost=9)] * 40, cost_budget=1)["adopt"]
