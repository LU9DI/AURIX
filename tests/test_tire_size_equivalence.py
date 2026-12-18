"""Tests: tire size equivalence (manual harness ok)."""
from aurix.tire_size_equivalence import equivalent_forms, transformed_queries
from aurix.evaluation.tire_size_equivalence import GUARD_QUERIES, run_gate

def test_forms():
    assert '175 65 aro 14' in equivalent_forms('175 65 r14')
    assert '175 65 14' in equivalent_forms('175 65r14')
    assert '225 45 r17' in equivalent_forms('22545r17')
    assert equivalent_forms('173 65 r14') == ()
    assert equivalent_forms('175 65 r25') == ()

def test_transform_requires_context():
    assert transformed_queries('175 65 r14') == ()
    out = transformed_queries('pneu 175 65 r14')
    assert 'pneu 175 65 aro 14' in out and 'pneu 175 65 14' in out
    assert 'pneu 175 65 r14' not in out

def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_gate():
    r = run_gate()
    assert r['pass'], r
    for a in ('r_query', 'aro_query', 'plain_query', 'glued_query'):
        assert r[a]['baseline_recall@10'] == 0.0
        assert r[a]['rescue_recall@10'] >= 0.5
if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
