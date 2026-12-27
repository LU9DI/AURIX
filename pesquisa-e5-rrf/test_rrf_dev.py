import tempfile
import unittest
from pathlib import Path
from rrf_dev import (
    rrf,
    metrics,
    paired_ci,
    errors,
    tune,
    route_weight,
    routed_rrf,
    tune_threshold,
    candidate_dev,
    gpt_gate,
    freeze_decision,
    absent_state,
    verify_provenance,
)
import absent_real as _ar

ROWS = [
    {"qid": "q1", "relevant": ["a"], "bm25": ["x", "a"], "e5": ["a"], "absent": False},
    {"qid": "q2", "relevant": ["b"], "bm25": ["b"], "e5": ["y"], "absent": False},
    {"qid": "q3", "relevant": [], "bm25": [], "e5": ["z"], "absent": True},
]


class T(unittest.TestCase):
    def test_rrf_weight(self):
        self.assertEqual(rrf(ROWS[0], 1.0)[0], "a")

    def test_metrics_absent(self):
        self.assertEqual(metrics(ROWS, "bm25", 3)["absent_return@3"], 0)
        self.assertEqual(metrics(ROWS, "e5", 3)["absent_return@3"], 1)

    def test_ci_errors_tune(self):
        self.assertEqual(paired_ci(ROWS, 3, 0.5, iters=100)["n"], 2)
        self.assertEqual(errors(ROWS, 3, 0.5)["both_hit"]["n"], 1)
        self.assertIn(tune(ROWS, 3), [i / 20 for i in range(21)])


class T2(unittest.TestCase):
    def test_cross_route_w08(self):
        r = {
            "qid": "x",
            "relevant": ["a"],
            "bm25": ["b"],
            "e5": ["a"],
            "absent": False,
            "qlang": "pt",
            "corpus_lang": "en",
        }
        self.assertEqual(route_weight(r), 0.8)
        self.assertEqual(routed_rrf(r)[0], "a")
        r["corpus_lang"] = "pt"
        self.assertEqual(route_weight(r), 0.5)

    def test_abstain_threshold(self):
        low = {
            "qid": "l",
            "relevant": [],
            "bm25": [],
            "e5": ["z"],
            "absent": True,
            "e5_scores": [0.1],
        }
        high = {
            "qid": "h",
            "relevant": ["a"],
            "bm25": [],
            "e5": ["a"],
            "absent": False,
            "e5_scores": [0.9],
        }
        self.assertEqual(routed_rrf(low, tau=0.5), [])
        self.assertEqual(routed_rrf(high, tau=0.5), ["a"])
        tau = tune_threshold([low, high], 3)
        self.assertGreater(tau, 0.05)
        self.assertLessEqual(tau, 0.9)

    def test_candidate(self):
        c = candidate_dev(ROWS, 3)
        self.assertEqual(c["candidate"]["w_e5_cross"], 0.8)
        self.assertEqual(c["candidate"]["k"], 60)


def _rows(n_abs=20, n_pres=20):
    rows = []
    for i in range(n_abs):
        rows.append(
            {
                "qid": f"a{i}",
                "relevant": [],
                "bm25": [],
                "e5": ["z"],
                "absent": True,
                "e5_scores": [0.1],
                "cross_lingual": False,
                "critical": ["z"],
            }
        )
    for i in range(n_pres):
        rows.append(
            {
                "qid": f"p{i}",
                "relevant": ["a"],
                "bm25": ["a"],
                "e5": ["a"],
                "absent": False,
                "e5_scores": [0.9],
                "cross_lingual": True,
                "qlang": "pt",
                "corpus_lang": "en",
            }
        )
    return rows


class T3(unittest.TestCase):
    def test_gpt_pass(self):
        g = gpt_gate(_rows(), 3, 0.5)
        self.assertEqual(g["status"], "PASS", g)

    def test_absent_first_blocks_routing(self):
        g = gpt_gate(_rows(), 3, 0.0)
        self.assertEqual(g["status"], "FAIL_ABSENT")
        self.assertIsNone(g["routing"])
        self.assertGreater(g["absent"]["critical_fabricated"], 0)


class T4(unittest.TestCase):
    def test_lang_detect(self):
        self.assertEqual(_ar.lang("De acordo com o trecho, qual seria a dica?"), "pt")
        self.assertEqual(_ar.lang("According to the passage, what would be considered?"), "en")

    def test_abstention_metrics(self):
        m = _ar.abstention([(0.9, False), (0.5, True)], 0.8)
        self.assertEqual((m["precision"], m["detection"]), (1.0, 1.0))


def _val(ci_lo, absent_rrf, absent_bm25):
    return {
        "cut": 3,
        "rrf_vs_bm25": {"delta_hit": 0.1, "ci95": [ci_lo, 0.2]},
        "rrf": {"absent_return@3": absent_rrf},
        "bm25": {"absent_return@3": absent_bm25},
    }


class T5(unittest.TestCase):
    def test_freeze_ok(self):
        self.assertTrue(freeze_decision([_val(0.01, 0.0, 0.0), _val(0.02, 0.01, 0.0)]))

    def test_absent_none_fail_closed(self):
        self.assertFalse(freeze_decision([_val(0.01, None, None), _val(0.01, 0.0, 0.0)]))
        self.assertFalse(freeze_decision([_val(0.01, 0.0, None), _val(0.01, 0.0, 0.0)]))

    def test_ci95_crossing_zero_no_freeze(self):
        self.assertFalse(freeze_decision([_val(-0.01, 0.0, 0.0), _val(0.01, 0.0, 0.0)]))
        self.assertFalse(freeze_decision([_val(0.0, 0.0, 0.0), _val(0.01, 0.0, 0.0)]))

    def test_absent_states_explicit(self):
        self.assertEqual(absent_state(_val(0.01, 0.0, 0.0))["status"], "PASS")
        self.assertEqual(absent_state(_val(0.01, 0.5, 0.0))["status"], "FAIL")
        self.assertEqual(absent_state(_val(0.01, None, None))["status"], "NOT_EVALUATED")
        self.assertEqual(absent_state({})["status"], "ERROR")
        self.assertEqual(absent_state(_val(0.01, 2.0, 0.0))["status"], "ERROR")
        g = gpt_gate([r for r in ROWS if not r["absent"]], 3, 0.0)
        self.assertEqual(g["status"], "NOT_EVALUATED")
        self.assertIsNone(g["routing"])

    def test_provenance_canonical_and_tamper_rejects_freeze(self):
        self.assertEqual(verify_provenance()["status"], "PASS")
        vals = [_val(0.01, 0.0, 0.0), _val(0.02, 0.0, 0.0)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "resultados.json"
            p.write_text("{}")
            prov = verify_provenance(p, Path(__file__).with_name("README.md"))
            self.assertEqual(prov["status"], "FAIL")
            self.assertFalse(freeze_decision(vals, prov))
            self.assertTrue(freeze_decision(vals, verify_provenance()))


if __name__ == "__main__":
    unittest.main()
