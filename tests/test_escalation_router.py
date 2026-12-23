import time
import unittest

from aurix.evaluation.escalation_router import (
    ENCODER_SLOTS,
    LOW_CONFIDENCE_THRESHOLD,
    EscalationRouter,
    escalation_enabled,
)

ON = {"AURIX_ESCALATION_SHADOW": "1"}
QUERY = "como configurar pods no cluster"


def counting_loader(calls, ids=("b", "a", "c")):
    def load():
        calls.append(1)
        return lambda q: list(ids)
    return load


class EscalationRouterTest(unittest.TestCase):
    def test_flag_default_off_never_loads_never_changes_ranking(self):
        calls = []
        router = EscalationRouter(counting_loader(calls), env={})
        result = router.route(QUERY, ["a", "b"], abstained=True)
        self.assertEqual(result.served_ids, ["a", "b"])
        self.assertFalse(result.escalated)
        self.assertEqual(result.reason, "disabled")
        self.assertEqual(calls, [])
        self.assertFalse(escalation_enabled({}))
        self.assertEqual(router.telemetry.skipped_disabled, 1)

    def test_confident_core_never_escalates(self):
        calls = []
        router = EscalationRouter(counting_loader(calls), env=ON)
        result = router.route(
            QUERY, ["a", "b"], confidence=LOW_CONFIDENCE_THRESHOLD
        )
        self.assertEqual(result.served_ids, ["a", "b"])
        self.assertFalse(result.escalated)
        self.assertEqual(calls, [])

    def test_no_signal_and_invalid_confidence_fail_closed(self):
        calls = []
        router = EscalationRouter(counting_loader(calls), env=ON)
        for confidence in (None, float("nan"), 1.5, True):
            result = router.route(QUERY, ["a"], confidence=confidence)
            self.assertFalse(result.escalated)
            self.assertEqual(result.served_ids, ["a"])
        self.assertEqual(calls, [])
        self.assertEqual(router.telemetry.skipped_no_signal, 4)

    def test_abstention_escalates_shadow_only_baseline_served(self):
        calls = []
        router = EscalationRouter(counting_loader(calls), env=ON)
        result = router.route(QUERY, ["a", "b"], abstained=True)
        self.assertTrue(result.escalated)
        self.assertEqual(result.reason, "abstained")
        self.assertEqual(result.served_ids, ["a", "b"])  # never promoted
        self.assertEqual(result.shadow_ids, ("b", "a", "c"))
        snap = router.telemetry.snapshot()
        self.assertEqual(snap["escalations"], 1)
        self.assertEqual(snap["would_change_top10"], 1)
        self.assertNotIn("pods", str(snap))  # no query text in telemetry

    def test_low_confidence_escalates_and_loader_is_lazy_once(self):
        calls = []
        router = EscalationRouter(counting_loader(calls), env=ON)
        for _ in range(2):
            result = router.route(QUERY, ["a"], confidence=0.1)
            self.assertTrue(result.escalated)
            self.assertEqual(result.reason, "low_confidence")
        self.assertEqual(len(calls), 1)

    def test_declared_slots_fail_closed_without_loading(self):
        for slot in ("bge-m3", "multilingual-e5-large", "hpsi"):
            self.assertFalse(ENCODER_SLOTS[slot].available)
            calls = []
            router = EscalationRouter(
                counting_loader(calls), slot=slot, env=ON
            )
            result = router.route(QUERY, ["a"], abstained=True)
            self.assertFalse(result.escalated)
            self.assertEqual(result.reason, "slot_unavailable")
            self.assertEqual(result.served_ids, ["a"])
            self.assertEqual(calls, [])

    def test_guard_blocks_before_loading(self):
        calls = []
        router = EscalationRouter(counting_loader(calls), env=ON)
        result = router.route("de a o que e", ["a"], abstained=True)
        self.assertFalse(result.escalated)
        self.assertEqual(result.reason, "guard:stopwords_only")
        self.assertEqual(calls, [])

    def test_loader_and_candidate_failures_fail_closed(self):
        def bad_loader():
            raise RuntimeError("no model")

        router = EscalationRouter(bad_loader, env=ON)
        for _ in range(2):
            result = router.route(QUERY, ["a"], abstained=True)
            self.assertEqual(result.served_ids, ["a"])
            self.assertFalse(result.escalated)
        self.assertEqual(router.telemetry.loader_calls, 1)  # no retry

        def boom(q):
            raise ValueError("x")

        router = EscalationRouter(lambda: boom, env=ON)
        result = router.route(QUERY, ["a"], abstained=True)
        self.assertEqual(result.reason, "candidate_failed")
        self.assertEqual(result.served_ids, ["a"])

    def test_latency_budget_discards_shadow(self):
        def slow(q):
            time.sleep(0.05)
            return ["b"]

        router = EscalationRouter(lambda: slow, env=ON, max_latency_ms=1.0)
        result = router.route(QUERY, ["a"], abstained=True)
        self.assertFalse(result.escalated)
        self.assertEqual(result.reason, "latency_budget")
        self.assertEqual(result.served_ids, ["a"])
        self.assertIsNone(result.shadow_ids)
        self.assertEqual(router.telemetry.latency_budget_violations, 1)
        self.assertGreaterEqual(router.telemetry.latency_ms_max, 50.0)

    def test_rss_budget_discards_shadow_when_growth_exceeds(self):
        # A zero growth budget plus a large allocation that raises peak
        # RSS proves the measured-RSS fail-closed path; on platforms
        # without ru_maxrss the router records no growth and this test
        # only checks the baseline is still served.
        def hungry(q):
            blob = bytearray(64 * 1024 * 1024)
            blob[::4096] = b"x" * (len(blob) // 4096)
            return ["b"]

        router = EscalationRouter(
            lambda: hungry, env=ON, max_rss_growth_bytes=0,
            max_latency_ms=60_000.0,
        )
        result = router.route(QUERY, ["a"], abstained=True)
        self.assertEqual(result.served_ids, ["a"])
        if router.telemetry.rss_growth_bytes_max:
            self.assertEqual(result.reason, "rss_budget")
            self.assertEqual(router.telemetry.rss_budget_violations, 1)

    def test_unknown_slot_and_bad_budgets_rejected(self):
        with self.assertRaises(ValueError):
            EscalationRouter(slot="nope", env=ON)
        with self.assertRaises(ValueError):
            EscalationRouter(env=ON, max_latency_ms=-1)
        with self.assertRaises(ValueError):
            EscalationRouter(env=ON, low_confidence_threshold=2.0)


if __name__ == "__main__":
    unittest.main()
