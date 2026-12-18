"""Tests: HDMI version equivalence (manual harness ok)."""
from aurix.hdmi_version_equivalence import equivalent_forms, transformed_queries
from aurix.evaluation.hdmi_version_equivalence import GUARD_QUERIES, run_gate

def test_forms():
    assert 'hdmi 48 gbps' in equivalent_forms('hdmi 2.1')
    assert 'hdmi 2 0' in equivalent_forms('hdmi 18gbps')
    assert 'hdmi 10 2 gbps' in equivalent_forms('hdmi1.4')
    assert equivalent_forms('hdmi 1.3') == ()
    assert equivalent_forms('hdmi 2.2') == ()
    assert equivalent_forms('hdmi 2.1a') == ()

def test_transform_requires_context():
    assert transformed_queries('hdmi 2.1') == ()
    out = transformed_queries('cabo hdmi 2.1')
    assert 'cabo hdmi 48 gbps' in out
    assert 'cabo hdmi2 1' in out
    assert 'cabo hdmi 2 1' not in out

def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_gate():
    r = run_gate()
    assert r['pass'], r
    for a in ('version_query', 'compact_query', 'speed_query'):
        assert r[a]['baseline_recall@10'] == 0.0
        assert r[a]['rescue_recall@10'] >= 0.5
if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
