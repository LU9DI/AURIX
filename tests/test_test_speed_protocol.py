"""Protocolo test-speed (benchmarks/test-speed): estágios, cache, CPU vs
wall e teto anti-limbo de INCONCLUSIVE_HOST (Lucas, 2026-12-19)."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "aurix_test_speed",
    Path(__file__).resolve().parents[1] / "benchmarks" / "test-speed"
    / "aurix_test_speed.py")
ts = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ts  # dataclass resolve __module__ via sys.modules
_SPEC.loader.exec_module(ts)


def _runner(verdicts):
    """stage_runner falso: devolve os vereditos em sequência e conta chamadas."""
    calls = []

    def run(name, n, cache_dir, use_cache, inject_fault=False):
        calls.append(name)
        return {"stage": name, "n": n,
                "verdict": verdicts[min(len(calls) - 1, len(verdicts) - 1)]}

    return run, calls


class TestTestSpeedProtocol(unittest.TestCase):
    def test_fold_accent(self):
        self.assertEqual(ts.fold("Informação"), "informacao")
        self.assertEqual(ts.fold("ÍNDICE"), "indice")

    def test_smoke_pass_and_triage_never_approves_gate(self):
        with tempfile.TemporaryDirectory() as d:
            out = ts.run_suite(Path(d), full=False)
        self.assertEqual(out["stages"][0]["verdict"], "PASS_TRIAGE")
        self.assertEqual(out["stages"][0]["recall_at_100"], 1.0)
        self.assertEqual(out["stages"][0]["telemetry_errors"], 0)
        self.assertFalse(out["gate_approved"])

    def test_early_stop_on_regression(self):
        with tempfile.TemporaryDirectory() as d:
            out = ts.run_suite(Path(d), inject_fault=True)
        self.assertEqual(out["aborted_at"], "smoke")
        self.assertEqual(len(out["stages"]), 1)  # não pagou 5k/20k

    def test_cache_hit_and_invalidation(self):
        with tempfile.TemporaryDirectory() as d:
            _, hit1 = ts.load_or_build(Path(d), 1000)
            _, hit2 = ts.load_or_build(Path(d), 1000)
            _, hit_seed = ts.load_or_build(Path(d), 1000, seed=7)
            self.assertFalse(hit1)
            self.assertTrue(hit2)
            self.assertFalse(hit_seed)
            self.assertNotEqual(ts.cache_key(1000, 42, 20, 10),
                                ts.cache_key(1000, 7, 20, 10))
            for f in Path(d).glob("corpus-*.json"):
                f.write_text("{lixo")  # cache corrompido nunca é aceito
            _, hit_corrupt = ts.load_or_build(Path(d), 1000)
            self.assertFalse(hit_corrupt)

    def test_host_stall_is_inconclusive_not_fail(self):
        base = {"recall_at_100": 1.0, "accent_recall": 1.0,
                "telemetry_errors": 0, "cpu_p95_ms": 8.86,
                "cpu_wall_ratio": 0.40}
        self.assertEqual(ts.judge(base), "INCONCLUSIVE_HOST")
        self.assertEqual(ts.judge({**base, "cpu_wall_ratio": 0.95}),
                         "PASS_TRIAGE")
        self.assertEqual(ts.judge({**base, "recall_at_100": 0.99,
                                   "cpu_wall_ratio": 0.95}), "FAIL")

    def test_concurrency_stall_inconclusive(self):
        r = ts.judge_concurrency(wall_s=1.0, cpu_s_total=1.6, workers=4,
                                 throughput_speedup=1.53, min_speedup=2.0)
        self.assertEqual(r["verdict"], "INCONCLUSIVE_HOST")
        r = ts.judge_concurrency(wall_s=1.0, cpu_s_total=3.8, workers=4,
                                 throughput_speedup=1.53, min_speedup=2.0)
        self.assertEqual(r["verdict"], "FAIL")

    # ---- Teto anti-limbo: INCONCLUSIVE_HOST nunca repete sem fim ----

    def test_inconclusive_cap_exhausted_is_terminal(self):
        run, calls = _runner(["INCONCLUSIVE_HOST"])  # host sempre em stall
        with tempfile.TemporaryDirectory() as d:
            out = ts.run_suite(Path(d), stage_runner=run)
        self.assertEqual(ts.MAX_INCONCLUSIVE_HOST_ATTEMPTS, 3)
        self.assertEqual(calls, ["smoke"] * 3)  # teto exato, sem 4ª tentativa
        self.assertEqual(out["verdict"], "INCONCLUSIVE_HOST_EXHAUSTED")
        self.assertEqual(out["stages"][-1]["verdict"],
                         "INCONCLUSIVE_HOST_EXHAUSTED")
        self.assertEqual(out["aborted_at"], "smoke")  # não pagou 5k/20k
        self.assertEqual(len(out["stages"]), 1)
        self.assertEqual(out["inconclusive_host_attempts"], 3)
        self.assertEqual([a["attempt"] for a in out["attempts"]], [1, 2, 3])
        self.assertFalse(out["gate_approved"])
        # Terminal visível no CI: exit não-zero, distinto de FAIL do código.
        self.assertEqual(ts.exit_code_for(out["verdict"]), 3)
        self.assertNotEqual(ts.exit_code_for(out["verdict"]), 0)

    def test_inconclusive_recovers_within_cap(self):
        run, calls = _runner(["INCONCLUSIVE_HOST", "INCONCLUSIVE_HOST",
                              "PASS_TRIAGE", "PASS_TRIAGE", "PASS_TRIAGE"])
        with tempfile.TemporaryDirectory() as d:
            out = ts.run_suite(Path(d), stage_runner=run)
        self.assertEqual(calls, ["smoke", "smoke", "smoke", "medium", "large"])
        self.assertEqual(out["verdict"], "PASS_TRIAGE")
        self.assertIsNone(out["aborted_at"])
        self.assertEqual(ts.exit_code_for(out["verdict"]), 0)

    def test_fail_is_not_retried(self):
        run, calls = _runner(["FAIL"])
        with tempfile.TemporaryDirectory() as d:
            out = ts.run_suite(Path(d), stage_runner=run)
        self.assertEqual(calls, ["smoke"])  # reprovação real não repete
        self.assertEqual(out["verdict"], "FAIL")
        self.assertEqual(ts.exit_code_for(out["verdict"]), 2)

    def test_cap_cannot_be_raised_or_zeroed(self):
        for bad in (0, -1, ts.MAX_INCONCLUSIVE_HOST_ATTEMPTS + 1):
            with self.assertRaises(ValueError):
                ts.run_suite(Path("."), max_inconclusive_attempts=bad)
        # Teto menor é permitido e também termina em EXHAUSTED.
        run, calls = _runner(["INCONCLUSIVE_HOST"])
        with tempfile.TemporaryDirectory() as d:
            out = ts.run_suite(Path(d), stage_runner=run,
                               max_inconclusive_attempts=1)
        self.assertEqual(calls, ["smoke"])
        self.assertEqual(out["verdict"], "INCONCLUSIVE_HOST_EXHAUSTED")

    def test_inconclusive_alone_is_never_success(self):
        self.assertNotEqual(ts.exit_code_for("INCONCLUSIVE_HOST"), 0)


if __name__ == "__main__":
    unittest.main()
