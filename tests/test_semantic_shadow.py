import unittest
from aurix.evaluation.semantic_shadow import (
    SemanticShadow,
    shadow_enabled,
    guard_reason,
    MAX_QUERY_CHARS,
)

ON = {"AURIX_SEMANTIC_SHADOW": "1"}


class T(unittest.TestCase):
    def test_default_off_lazy_never_loads(self):
        calls = []
        s = SemanticShadow(lambda: calls.append(1) or (lambda q: ["x"]), env={})
        self.assertEqual(s.run("q", ["a", "b"]), ["a", "b"])
        self.assertEqual(calls, [])
        self.assertEqual(s.telemetry.skipped_disabled, 1)
        self.assertFalse(shadow_enabled({}))

    def test_enabled_shadow_never_changes_baseline(self):
        s = SemanticShadow(lambda: lambda q: ["b", "a", "c"], env=ON)
        self.assertEqual(s.run("q", ["a", "b"]), ["a", "b"])
        t = s.telemetry.snapshot()
        self.assertEqual(t["runs"], 1)
        self.assertEqual(t["would_change_top10"], 1)
        self.assertEqual(t["mean_overlap_top10"], 2)

    def test_lazy_once(self):
        calls = []
        s = SemanticShadow(lambda: calls.append(1) or (lambda q: ["a"]), env=ON)
        s.run("q", ["a"])
        s.run("q2", ["a"])
        self.assertEqual(len(calls), 1)

    def test_loader_failure_fail_closed_no_retry(self):
        calls = []

        def bad():
            calls.append(1)
            raise RuntimeError("no model")

        s = SemanticShadow(bad, env=ON)
        self.assertEqual(s.run("q", ["a"]), ["a"])
        self.assertEqual(s.run("q", ["a"]), ["a"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(s.telemetry.errors, 1)

    def test_candidate_failure_fail_closed(self):
        def boom(q):
            raise ValueError("x")

        s = SemanticShadow(lambda: boom, env=ON)
        self.assertEqual(s.run("q", ["a"]), ["a"])
        self.assertEqual(s.telemetry.errors, 1)
        self.assertEqual(s.telemetry.runs, 0)

    def test_telemetry_no_query_text(self):
        s = SemanticShadow(lambda: lambda q: ["a"], env=ON)
        s.run("segredo", ["a"])
        self.assertNotIn("segredo", str(s.telemetry.snapshot()))

    def test_guard_reasons(self):
        self.assertEqual(guard_reason(""), "empty")
        self.assertEqual(guard_reason("  !!! 😀"), "empty")
        self.assertEqual(guard_reason("de a o que e"), "stopwords_only")
        self.assertEqual(guard_reason("the of and to"), "stopwords_only")
        self.assertEqual(guard_reason("x" * (MAX_QUERY_CHARS + 1)), "too_long")
        self.assertIsNone(guard_reason("pod " * (MAX_QUERY_CHARS // 4)))
        self.assertIsNone(guard_reason("como configurar pods"))

    def test_guard_skips_without_loading_encoder(self):
        calls = []
        s = SemanticShadow(lambda: calls.append(1) or (lambda q: ["x"]), env=ON)
        for q in ["", "de a o", "palavra " * 30000]:
            self.assertEqual(s.run(q, ["a"]), ["a"])
        self.assertEqual(calls, [])
        self.assertEqual(s.telemetry.runs, 0)
        self.assertEqual(
            s.telemetry.skipped_guard, {"empty": 1, "stopwords_only": 1, "too_long": 1}
        )

    def test_guard_vocab_invalid_minimo(self):
        self.assertEqual(guard_reason("123456 789"), "vocab_invalid")
        self.assertEqual(guard_reason("a3f9c1e8b7d24f60a1c9"), "vocab_invalid")
        self.assertEqual(guard_reason("zxqwkj vbnmrt"), "vocab_invalid")
        # OOV conceitual PT nao barra: e o resgate do encoder
        self.assertIsNone(
            guard_reason("recipiente ajustes pares chave valor madrugada")
        )
        self.assertIsNone(guard_reason("orquestracao conteineres escalonamento"))
        self.assertIsNone(guard_reason("html http grpc"))
        self.assertIsNone(guard_reason("erro 500 no servidor"))  # digito + palavra util

    def test_guard_vocab_invalid_sem_load(self):
        calls = []
        s = SemanticShadow(lambda: calls.append(1) or (lambda q: ["x"]), env=ON)
        self.assertEqual(s.run("a3f9c1e8b7d24f60a1c9", ["a"]), ["a"])
        self.assertEqual(calls, [])
        self.assertEqual(s.telemetry.skipped_guard, {"vocab_invalid": 1})


if __name__ == "__main__":
    unittest.main()
