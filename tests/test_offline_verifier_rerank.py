import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location(
    "ev", pathlib.Path(__file__).parent.parent / "research/offline-verifier-rerank/evaluate.py"
)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def evaluate(records, **kw):
    kw.setdefault(
        "held_out_pools",
        sorted(
            {
                r["pool"]
                for r in records
                if isinstance(r, dict) and isinstance(r.get("pool"), str) and r["pool"]
            }
        )
        or ["real"],
    )
    kw.setdefault("cost_budget", 1)
    kw.setdefault("min_gain", 0)
    kw.setdefault("seed", 0)
    kw.setdefault("resamples", 2000)
    kw.setdefault("top_k", 2)
    kw.setdefault("alpha", 0.05)
    kw.setdefault("min_pool_n", 1)
    return ev.evaluate(records, **kw)


def rec(pool, correct, scores, cost=1):
    return {"pool": pool, "correct": correct, "scores": scores, "cost": cost}


def test_gain_adopted_only_with_ci_and_no_pool_regression():
    r = evaluate([rec("real", [False, True], [0, 1])] * 40)
    assert r["gain"] == 1 and r["adopt"]
    r = evaluate([rec("real", [True, False], [0, 1])] * 40)
    assert r["gain"] == -1 and not r["adopt"]
    r = evaluate([rec("a", [False, True], [0, 1])] * 40 + [rec("b", [True, False], [0, 1])] * 5)
    assert not r["adopt"]  # pool b regresses
    assert not evaluate([rec("a", [False, True], [0, 1], cost=9)] * 40, cost_budget=1)["adopt"]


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
            evaluate(records)
    for kwargs in (
        {"resamples": 0},
        {"resamples": True},
        {"cost_budget": math.nan},
        {"seed": True},
    ):
        with pytest.raises(ValueError):
            evaluate(good, **kwargs)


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
            evaluate(records, cost_budget=0)
    with pytest.raises(ValueError):
        evaluate({"a": good})


def test_held_out_pools_must_be_declared_before_scoring():
    import pytest

    good = [rec("real", [False, True], [0, 1])] * 40
    with pytest.raises(ValueError):  # no declaration at all
        ev.evaluate(good)
    for pools in ([], ["real", "real"], [""], "real", [1]):
        with pytest.raises(ValueError):
            ev.evaluate(good, held_out_pools=pools, cost_budget=1, min_gain=0, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    with pytest.raises(ValueError):  # undeclared scaffold pool leaks in
        ev.evaluate(good + [rec("scaffold", [False, True], [0, 1])], held_out_pools=["real"], cost_budget=1, min_gain=0, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    r = ev.evaluate(good, held_out_pools=["real", "bench"], cost_budget=1, min_gain=0, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)  # declared, unmeasured
    assert r["missing_pools"] == ["bench"] and not r["adopt"]
    r = ev.evaluate(good, held_out_pools=["real"], cost_budget=1, min_gain=0, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    assert r["held_out_pools"] == ["real"] and r["missing_pools"] == [] and r["adopt"]


def test_cost_budget_must_be_declared_before_scoring():
    import pytest

    good = [rec("real", [False, True], [0, 1], cost=999)] * 40
    with pytest.raises(ValueError):  # undeclared budget is not unlimited
        ev.evaluate(good, held_out_pools=["real"], min_gain=0)
    for budget in (True, -1, "1"):
        with pytest.raises(ValueError):
            ev.evaluate(good, held_out_pools=["real"], cost_budget=budget, min_gain=0)
    r = ev.evaluate(good, held_out_pools=["real"], cost_budget=1, min_gain=0, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    assert r["cost_budget"] == 1 and not r["cost_ok"] and not r["adopt"]
    r = ev.evaluate(good, held_out_pools=["real"], cost_budget=999, min_gain=0, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    assert r["cost_ok"] and r["adopt"]


def test_min_gain_must_be_declared_before_scoring():
    import math

    import pytest

    good = [rec("real", [False, True], [0, 1])] * 40  # gain == 1, CI excludes 0
    with pytest.raises(ValueError):  # undeclared floor is not zero
        ev.evaluate(good, held_out_pools=["real"], cost_budget=1)
    for floor in (True, -0.1, math.nan, math.inf, "0"):
        with pytest.raises(ValueError):
            ev.evaluate(good, held_out_pools=["real"], cost_budget=1, min_gain=floor, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    r = ev.evaluate(good, held_out_pools=["real"], cost_budget=1, min_gain=0.5, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    assert r["min_gain"] == 0.5 and r["adopt"]
    r = ev.evaluate(good, held_out_pools=["real"], cost_budget=1, min_gain=1, seed=0, resamples=2000, top_k=2, alpha=0.05, min_pool_n=1)
    assert not r["adopt"]  # gain == floor: trivial-vs-declared, do not adopt


def test_bootstrap_seed_and_resamples_must_be_declared():
    import pytest

    good = [rec("real", [False, True], [0, 1])] * 40
    base = dict(held_out_pools=["real"], cost_budget=1, min_gain=0, top_k=2, alpha=0.05, min_pool_n=1)
    with pytest.raises(ValueError):  # undeclared: no silent defaults
        ev.evaluate(good, **base)
    with pytest.raises(ValueError):
        ev.evaluate(good, seed=0, **base)
    with pytest.raises(ValueError):
        ev.evaluate(good, resamples=2000, **base)
    for kw in ({"seed": True, "resamples": 2000}, {"seed": 0, "resamples": 99}):
        with pytest.raises(ValueError):
            ev.evaluate(good, **base, **kw)
    r = ev.evaluate(good, seed=7, resamples=500, **base)
    assert r["seed"] == 7 and r["resamples"] == 500 and r["adopt"]


def test_top_k_must_be_declared_and_enforced():
    import pytest

    good = [rec("real", [False, True], [0, 1])] * 40
    base = {"held_out_pools": ["real"], "cost_budget": 1, "min_gain": 0, "seed": 0, "resamples": 2000, "alpha": 0.05, "min_pool_n": 1}
    with pytest.raises(ValueError):  # undeclared k is not any-k
        ev.evaluate(good, **base)
    for k in (True, 1, 2.0, "2"):
        with pytest.raises(ValueError):
            ev.evaluate(good, top_k=k, **base)
    with pytest.raises(ValueError):  # expanded pool only where verifier wins
        ev.evaluate(good + [rec("real", [False, False, True], [0, 0, 1])], top_k=2, **base)
    r = ev.evaluate([rec("real", [False, False, True], [0, 0, 1])] * 40, top_k=3, **base)
    assert r["top_k"] == 3 and r["adopt"]


def test_alpha_must_be_declared_before_scoring():
    import pytest

    good = [rec("real", [False, True], [0, 1])] * 40
    for alpha in (None, 0, 1, -0.1, True, float("nan")):
        with pytest.raises(ValueError):
            evaluate(good, alpha=alpha)
    narrow = evaluate(good, alpha=0.5)
    wide = evaluate(good, alpha=0.01)
    assert narrow["alpha"] == 0.5
    assert narrow["ci95"][0] >= wide["ci95"][0]

def test_min_pool_n_declared_and_blocks_tiny_pool():
    import pytest
    recs=[rec("a",[False,True],[0,1])]*40+[rec("b",[False,True],[0,1])]*5
    r=evaluate(recs,min_pool_n=10)
    assert not r["adopt"] and r["insufficient_pools"]==["b"] and r["min_pool_n"]==10
    assert evaluate(recs,min_pool_n=5)["adopt"]
    for bad in (None,0,True,1.5):
        with pytest.raises(ValueError):
            evaluate(recs, min_pool_n=bad)

def test_tied_top_score_earns_no_rerank_credit():
    r = evaluate([rec("real", [False, True], [1, 1])] * 40)
    assert r["gain"] == 0 and not r["adopt"]
    r = evaluate([rec("real", [True, False], [1, 1])] * 40)
    assert r["gain"] == 0

def test_alpha_resamples_must_resolve_ci_tails():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    with pytest.raises(ValueError, match="resolve CI tails"):
        evaluate(good, alpha=0.001, resamples=100)
    assert evaluate(good, alpha=0.01, resamples=200)["alpha"] == 0.01

def test_pool_names_nonblank_distinct_after_strip():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    for pools in ([" "], ["real", " real "], ["real", "real "]):
        with pytest.raises(ValueError, match="held_out_pools"):
            evaluate(good, held_out_pools=pools)

def test_pool_identity_is_stripped_name():
    recs = [rec(" real ", [False, True], [0, 1])] * 40
    r = evaluate(recs, held_out_pools=["real"])
    assert r["adopt"] and list(r["pools"]) == ["real"] and r["held_out_pools"] == ["real"]
    r = evaluate([rec("real", [False, True], [0, 1])] * 40, held_out_pools=[" real "])
    assert r["adopt"] and r["missing_pools"] == []


def test_top_k_bounded():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    with pytest.raises(ValueError, match="top_k"):
        evaluate(good, top_k=1001)


def test_bootstrap_bounds_declared():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    for kw in ({"resamples": 100_001}, {"seed": -1}, {"seed": 2**31}):
        with pytest.raises(ValueError):
            evaluate(good, **kw)
    assert evaluate(good, seed=2**31 - 1)["seed"] == 2**31 - 1


def test_held_out_pools_bounded():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    for pools in ([f"p{i}" for i in range(1001)], ["x" * 201]):
        with pytest.raises(ValueError, match="held_out_pools"):
            evaluate(good, held_out_pools=pools)


def test_bootstrap_total_work_bounded():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 101
    with pytest.raises(ValueError, match="bootstrap work"):
        evaluate(good, resamples=100_000)
    assert evaluate(good, resamples=2000)["n"] == 101


def test_min_gain_above_one_rejected():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    with pytest.raises(ValueError, match="min_gain"):
        evaluate(good, min_gain=5)
    assert evaluate(good, min_gain=0.05)["min_gain"] == 0.05

def test_min_pool_n_above_records_rejected():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    with pytest.raises(ValueError, match="min_pool_n"):
        evaluate(good, min_pool_n=41)
    assert evaluate(good, min_pool_n=40)["min_pool_n"] == 40

def test_scan_total_work_bounded():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 10001
    with pytest.raises(ValueError, match="scan work"):
        evaluate(good, top_k=1000, resamples=100)

def test_declared_pools_must_not_exceed_records():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    with pytest.raises(ValueError, match="held_out_pools"):
        evaluate(good, held_out_pools=[f"p{i}" for i in range(41)])

def test_alpha_above_half_rejected():
    import pytest
    good = [rec("real", [False, True], [0, 1])] * 40
    with pytest.raises(ValueError, match="alpha"):
        evaluate(good, alpha=0.9)
    assert evaluate(good, alpha=0.5)["alpha"] == 0.5

def test_pools_times_min_pool_n_must_not_exceed_records():
    import pytest
    good = [rec("a", [False, True], [0, 1])] * 20 + [rec("b", [False, True], [0, 1])] * 20
    with pytest.raises(ValueError, match="min_pool_n"):
        evaluate(good, held_out_pools=["a", "b"], min_pool_n=21)
    assert evaluate(good, held_out_pools=["a", "b"], min_pool_n=20)["adopt"]
