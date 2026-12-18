"""Tests: paint-package equivalence (manual harness ok)."""
from aurix.paint_package_equivalence import equivalent_forms, transformed_queries
from aurix.evaluation.paint_package_equivalence import GUARD_QUERIES, run_gate

def test_forms():
    assert '3 6 litros' in equivalent_forms('galao')
    assert 'galao' in equivalent_forms('3600 ml')
    assert '900 ml' in equivalent_forms('quartinho')
    assert 'lata' in equivalent_forms('18 litros')
    assert equivalent_forms('5 litros') == ()
    assert equivalent_forms('3 litros') == ()
    assert equivalent_forms('balde') == ()

def test_transform_requires_context():
    assert transformed_queries('galao') == ()
    assert transformed_queries('3,6 litros') == ()
    out = transformed_queries('tinta galao')
    assert 'tinta 3 6 litros' in out
    assert 'tinta 3600 ml' in out
    assert 'tinta galao' not in out
    assert 'esmalte quartinho' in transformed_queries('esmalte 0,9 litro')
    assert 'verniz lata' in transformed_queries('verniz 18000 ml')

def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_gate():
    r = run_gate()
    assert r['pass'], r
    for a in ('trade_query', 'numeric_query', 'ml_query'):
        assert r[a]['baseline_recall@10'] == 0.0
        assert r[a]['rescue_recall@10'] >= 0.5
if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
