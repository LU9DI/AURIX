"""Tests: TV diagonal equivalence (manual harness ok)."""
from aurix.tv_diagonal_equivalence import equivalent_forms, transformed_queries
from aurix.evaluation.tv_diagonal_equivalence import GUARD_QUERIES, run_gate

def test_forms():
    assert '140 cm' in equivalent_forms('55 polegadas')
    assert '43 pol' in equivalent_forms('109cm')
    assert '81 centimetros' in equivalent_forms('32pol')
    assert equivalent_forms('40 polegadas') == ()
    assert equivalent_forms('102 cm') == ()
    assert equivalent_forms('55') == ()

def test_transform_requires_context():
    assert transformed_queries('55 polegadas') == ()
    out = transformed_queries('tv 55 polegadas')
    assert 'tv 140 cm' in out
    assert 'tv 140cm' in out
    assert 'tv 55 polegadas' not in out
    assert 'televisor 43 pol' in transformed_queries('televisor 109 centimetros')

def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_gate():
    r = run_gate()
    assert r['pass'], r
    for a in ('inch_query', 'compact_query', 'cm_query'):
        assert r[a]['baseline_recall@10'] == 0.0
        assert r[a]['rescue_recall@10'] >= 0.5
if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
