"""Qrels seladas: hash no manifesto, dev/held-out separados e disjuntos."""
import importlib.util
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "benchmarks" / "qrels" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


selar = load("selar")
cb = load("consent_basis")


def mk_queries(n):
    return [{"query_id": f"q{i}", "julgamentos": [
        {"doc_id": f"d{i}", "grau": i % 4, "anotadores": ["a", "b"]}]}
        for i in range(n)]


class QrelsSeloTest(unittest.TestCase):
    def test_split_disjunto_deterministico(self):
        qs = mk_queries(1000)
        d1, h1 = selar.split(qs)
        d2, h2 = selar.split(qs)
        self.assertEqual([q["query_id"] for q in d1],
                         [q["query_id"] for q in d2])
        self.assertFalse({q["query_id"] for q in d1}
                         & {q["query_id"] for q in h1})

    def test_manifesto_hashes_separados_e_verify(self):
        qs = mk_queries(1500)
        m = selar.seal(qs)
        self.assertGreaterEqual(m["dev_n"], 300)
        self.assertGreaterEqual(m["heldout_n"], 600)
        self.assertNotEqual(m["dev_sha256"], m["heldout_sha256"])
        self.assertTrue(selar.verify(qs, m))
        qs[0]["julgamentos"][0]["grau"] = (
            qs[0]["julgamentos"][0]["grau"] + 1) % 4
        self.assertFalse(selar.verify(qs, m))  # adulteração quebra o selo

    def test_recusa_abaixo_do_minimo(self):
        with self.assertRaises(ValueError):
            selar.seal(mk_queries(100))


class ConsentBasisTest(unittest.TestCase):
    def doc(self, **over):
        base = {"basis": "licenca_publica", "licenca": "CC-BY-4.0",
                "finalidade": "avaliação de busca",
                "retencao_ate": "2027-12-31",
                "revogacao": "remover do índice em 30d", "fonte": "BEIR fiqa"}
        base.update(over)
        return {"id": "d1", "consent_basis": base}

    def test_valido_e_sem_basis_rejeita(self):
        today = date(2026, 12, 21)
        self.assertEqual(cb.validate(self.doc(), today), [])
        self.assertTrue(cb.validate({"id": "x"}, today))


if __name__ == "__main__":
    unittest.main()
