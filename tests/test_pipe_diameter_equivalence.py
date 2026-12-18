"""Tests: pipe diameter equivalence (manual harness ok)."""
from aurix.pipe_diameter_equivalence import (
    equivalent_forms, transformed_queries)
from aurix.evaluation.pipe_diameter_equivalence import (
    GUARD_QUERIES, run_gate)
def test_forms():
    assert "dn15" in equivalent_forms("20 mm")
    assert "1 2 polegada" in equivalent_forms("dn 15")
    assert "60 mm" in equivalent_forms("2 polegadas")
    assert equivalent_forms("22 mm")==()
    assert equivalent_forms("dn18")==()
def test_transform_requires_context():
    assert transformed_queries("20 mm")==()
    out=transformed_queries("cano 20 mm")
    assert "cano dn15" in out and "cano 1 2 polegada" in out
    assert "cano 20 mm" not in out
def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q)==(), q
def test_gate():
    r=run_gate(); assert r["pass"], r
    for a in ("mm_query","dn_query","inch_query","glued_query"):
        assert r[a]["baseline_recall@10"]==0.0
        assert r[a]["rescue_recall@10"]>=0.5  # dn arm 10/12: integer-inch subset match, see manifest
if __name__=="__main__":
    for name,fn in sorted(globals().items()):
        if name.startswith("test_"): fn(); print("ok",name)
