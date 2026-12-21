"""Coleta de qrels: folha cega, consentimento, kappa, adjudicação."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "coleta", ROOT / "benchmarks" / "qrels" / "coleta.py")
coleta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coleta)

CB = {"basis": "licenca_publica", "licenca": "CC-BY-4.0",
      "finalidade": "avaliação de busca", "retencao_ate": "2027-12-31",
      "revogacao": "remover do pool", "fonte": "corpus licenciado"}


def pool(**kw):
    base = {"query_id": "q1", "query": "busca fiscal", "doc_id": "d1",
            "titulo": "Doc", "trecho": "texto", "consent_basis": CB}
    return [base | kw]


class ColetaTest(unittest.TestCase):
    def test_folha_cega_sem_grau(self):
        folha = coleta.gerar_folha(pool())
        self.assertIsNone(folha[0]["grau"])
        self.assertNotIn("consent_basis", folha[0])

    def test_pool_recusa_nao_cego_e_sem_consentimento(self):
        with self.assertRaisesRegex(ValueError, "não-cego"):
            coleta.gerar_folha(pool(rank=1))
        with self.assertRaisesRegex(ValueError, "consent_basis ausente"):
            coleta.gerar_folha([{k: v for k, v in pool()[0].items()
                                 if k != "consent_basis"}])

    def test_consenso_entra_divergencia_fica_fora(self):
        f1 = [{"query_id": "q1", "query": "x", "doc_id": "d1", "grau": 3,
               "anotador": "ana"},
              {"query_id": "q1", "query": "x", "doc_id": "d2", "grau": 0,
               "anotador": "ana"}]
        f2 = [{"query_id": "q1", "query": "x", "doc_id": "d1", "grau": 3,
               "anotador": "bob"},
              {"query_id": "q1", "query": "x", "doc_id": "d2", "grau": 2,
               "anotador": "bob"}]
        queries, rel = coleta.ingerir([f1, f2])
        self.assertEqual([j["doc_id"] for j in queries[0]["julgamentos"]],
                         ["d1"])
        self.assertEqual(rel["divergentes_sem_adjudicacao"][0]["doc_id"], "d2")
        self.assertGreater(rel["faltam_dev"], 0)
        self.assertEqual(rel["pares_dupla_anotacao"], 2)

    def test_adjudicacao_libera_divergente(self):
        folhas = [[{"query_id": "q1", "query": "x", "doc_id": "d1",
                    "grau": 0, "anotador": "ana"}],
                  [{"query_id": "q1", "query": "x", "doc_id": "d1",
                    "grau": 2, "anotador": "bob"}],
                  [{"query_id": "q1", "query": "x", "doc_id": "d1",
                    "grau": 1, "anotador": "juiz", "adjudicado": True}]]
        queries, rel = coleta.ingerir(folhas)
        j = queries[0]["julgamentos"][0]
        self.assertEqual(j["grau"], 1)
        self.assertEqual(j["anotadores"], ["ana", "bob", "juiz"])
        self.assertEqual(rel["divergentes_sem_adjudicacao"], [])

    def test_recusa_sem_anotador_ou_grau(self):
        with self.assertRaisesRegex(ValueError, "obrigatórios"):
            coleta.ingerir([[{"query_id": "q1", "doc_id": "d1",
                              "grau": None, "anotador": "ana"}]])

    def test_kappa(self):
        self.assertEqual(coleta.kappa([(0, 0), (3, 3)]), 1.0)
        self.assertIsNone(coleta.kappa([]))
        self.assertLess(coleta.kappa([(0, 3), (3, 0)]), 0)


if __name__ == "__main__":
    unittest.main()
