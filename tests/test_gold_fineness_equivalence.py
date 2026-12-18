"""Tests: gold fineness equivalence (manual harness ok)."""
from aurix.gold_fineness_equivalence import equivalent_forms, transformed_queries
from aurix.evaluation.gold_fineness_equivalence import GUARD_QUERIES, run_gate

def test_forms():
    assert '750' in equivalent_forms('18k')
    assert '18 quilates' in equivalent_forms('750 milesimos')
    assert '999' in equivalent_forms('24 kt')
    assert equivalent_forms('12k') == ()
    assert equivalent_forms('1000') == ()

def test_transform_requires_context():
    assert transformed_queries('18k') == ()
    out = transformed_queries('ouro 18k')
    assert 'ouro 750' in out and 'ouro 18 quilates' in out
    assert 'ouro 18k' not in out

def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_gate():
    r = run_gate()
    assert r['pass'], r
    for a in ('k_query', 'quilates_query', 'fineness_query', 'milesimos_query'):
        assert r[a]['baseline_recall@10'] == 0.0
        assert r[a]['rescue_recall@10'] >= 0.5
if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
