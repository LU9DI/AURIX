"""Tests: Wi-Fi generation equivalence (manual harness ok)."""
from aurix.wifi_generation_equivalence import equivalent_forms, transformed_queries
from aurix.evaluation.wifi_generation_equivalence import GUARD_QUERIES, run_gate

def test_forms():
    assert '802 11ax' in equivalent_forms('wifi 6')
    assert 'wifi 7' in equivalent_forms('ieee 802.11be')
    assert 'wi fi 5' in equivalent_forms('802.11ac')
    assert equivalent_forms('wifi 8') == ()
    assert equivalent_forms('802.11ad') == ()

def test_transform_requires_context():
    assert transformed_queries('wifi 6') == ()
    out = transformed_queries('roteador wifi 6')
    assert 'roteador 802 11ax' in out
    assert 'roteador wi fi 6' in out
    assert 'roteador wifi 6' not in out

def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_gate():
    r = run_gate()
    assert r['pass'], r
    for a in ('wifi_query', 'wifispaced_query', 'std_query', 'ieee_query'):
        assert r[a]['baseline_recall@10'] == 0.0
        assert r[a]['rescue_recall@10'] >= 0.5
if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
