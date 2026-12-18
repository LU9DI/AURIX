"""Tests: USB generation equivalence (manual harness ok)."""
from aurix.usb_generation_equivalence import equivalent_forms, transformed_queries
from aurix.evaluation.usb_generation_equivalence import GUARD_QUERIES, run_gate

def test_forms():
    assert 'usb 5 gbps' in equivalent_forms('usb 3.0')
    assert 'usb 3 2 gen 1' in equivalent_forms('usb 5gbps')
    assert 'usb 3 1 gen 2' in equivalent_forms('usb 3.2 gen 2')
    assert 'usb 480 mbps' in equivalent_forms('usb2.0')
    assert equivalent_forms('usb 3.1') == ()
    assert equivalent_forms('usb 3.2') == ()
    assert equivalent_forms('usb4') == ()

def test_transform_requires_context():
    assert transformed_queries('usb 3.0') == ()
    out = transformed_queries('cabo usb 3.0')
    assert 'cabo usb 3 2 gen 1' in out
    assert 'cabo usb 5 gbps' in out
    assert 'cabo usb 3 0' not in out

def test_guards_refused():
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_gate():
    r = run_gate()
    assert r['pass'], r
    for a in ('legacy_query', 'gen_query', 'speed_query'):
        assert r[a]['baseline_recall@10'] == 0.0
        assert r[a]['rescue_recall@10'] >= 0.5
if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
