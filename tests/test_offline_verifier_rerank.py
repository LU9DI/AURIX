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


def test_rejects_nonfinite_and_malformed_inputs():
    import math

    import pytest

    good = [rec("real", [False, True], [0, 1])] * 40
    bad = [
        [rec("real", [False, True], [0, math.inf])] * 40,
        [rec("real", [False, True], [0, math.nan])] * 40,
        [rec("real", ["no", "yes"], [0, 1])] * 40,
        [rec("real", [False, True], [0, 1], cost=math.nan)] * 40,
        [rec("", [False, True], [0, 1])] * 40,
    ]
    for records in bad:
        with pytest.raises(ValueError):
            ev.evaluate(records)
    for kwargs in ({"resamples": 0}, {"resamples": True}, {"cost_budget": math.nan}, {"seed": True}):
        with pytest.raises(ValueError):
            ev.evaluate(good, **kwargs)


def test_rejects_unmeasured_cost_and_malformed_records():
    import pytest

    good = rec("real", [False, True], [0, 1])
    bad = [
        [{k: v for k, v in good.items() if k != "cost"}] * 40,  # unmeasured cost != 0
        [dict(good, tuned_on_heldout=True)] * 40,  # unknown field
        [dict(good, correct={True: 1, False: 2})] * 40,  # dict, not candidate list
        [dict(good, scores={0: 0, 1: 1})] * 40,
        [None] * 40,
    ]
    for records in bad:
        with pytest.raises(ValueError):
            ev.evaluate(records, cost_budget=0)
    with pytest.raises(ValueError):
        ev.evaluate({"a": good})
