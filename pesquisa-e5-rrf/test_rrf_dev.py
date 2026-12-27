import unittest
from rrf_dev import rrf, metrics, paired_ci, errors, tune
ROWS=[
 {"qid":"q1","relevant":["a"],"bm25":["x","a"],"e5":["a"],"absent":False},
 {"qid":"q2","relevant":["b"],"bm25":["b"],"e5":["y"],"absent":False},
 {"qid":"q3","relevant":[],"bm25":[],"e5":["z"],"absent":True},
]
class T(unittest.TestCase):
 def test_rrf_weight(self): self.assertEqual(rrf(ROWS[0],1.0)[0],"a")
 def test_metrics_absent(self):
  self.assertEqual(metrics(ROWS,"bm25",3)["absent_return@3"],0)
  self.assertEqual(metrics(ROWS,"e5",3)["absent_return@3"],1)
 def test_ci_errors_tune(self):
  self.assertEqual(paired_ci(ROWS,3,.5,iters=100)["n"],2)
  self.assertEqual(errors(ROWS,3,.5)["both_hit"]["n"],1)
  self.assertIn(tune(ROWS,3),[i/20 for i in range(21)])
if __name__=="__main__": unittest.main()
