"""Preemptive deadline: real kill of a stuck worker, measured."""

import signal
import time
import unittest

from aurix.preemptive_deadline import run_preemptive


def _sleep_and_return(seconds, value="done"):
    time.sleep(seconds)
    return value


def _ignore_sigterm_and_sleep(seconds):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(seconds)
    return "never"


def _boom():
    raise ValueError("worker boom")


class PreemptiveDeadlineTest(unittest.TestCase):
    def test_completed_within_budget(self):
        result = run_preemptive(_sleep_and_return, 5.0, args=(0.01, "ok"))
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.value, "ok")
        self.assertEqual(result.deadline_violations, 0)
        self.assertLess(result.elapsed_seconds, 2.0)

    def test_stuck_worker_is_killed_inside_budget(self):
        started = time.monotonic()
        result = run_preemptive(_sleep_and_return, 0.2, args=(30.0,))
        elapsed = time.monotonic() - started
        self.assertEqual(result.status, "timed_out")
        self.assertEqual(result.deadline_violations, 1)
        self.assertTrue(result.terminated or result.killed)
        self.assertIsNotNone(result.worker_exitcode)
        # Killed near the 0.2s budget, nowhere near the 30s sleep.
        self.assertLess(elapsed, 3.0)
        self.assertGreaterEqual(result.elapsed_seconds, 0.2)

    def test_sigterm_ignoring_worker_is_sigkilled(self):
        result = run_preemptive(
            _ignore_sigterm_and_sleep, 0.2, args=(30.0,),
            kill_grace_seconds=0.3,
        )
        self.assertEqual(result.status, "timed_out")
        self.assertTrue(result.killed)
        self.assertLess(result.elapsed_seconds, 3.0)

    def test_zero_timeout_never_starts_no_violation(self):
        result = run_preemptive(_sleep_and_return, 0, args=(30.0,))
        self.assertEqual(result.status, "not_started")
        self.assertEqual(result.deadline_violations, 0)
        self.assertIsNone(result.worker_pid)

    def test_worker_error_reported_not_raised(self):
        result = run_preemptive(_boom, 5.0)
        self.assertEqual(result.status, "error")
        self.assertEqual(result.error_type, "ValueError")
        self.assertIn("worker boom", result.error_message)
        self.assertEqual(result.deadline_violations, 0)

    def test_invalid_timeout_rejected(self):
        for bad in (-1, float("nan"), float("inf"), True, "5"):
            with self.assertRaises(ValueError):
                run_preemptive(_sleep_and_return, bad, args=(0,))


if __name__ == "__main__":
    unittest.main()
