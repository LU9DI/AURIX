"""Tests for screw-thread equivalence (manual harness;
pytest absent in staging VM, declared)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aurix.screw_thread_equivalence import equivalent_forms, transformed_queries, search_screw_thread_equivalence
from aurix.evaluation.screw_thread_equivalence import GUARD_QUERIES, TinyIndex, run_gate

def test_equivalent_forms_closed_table():
    assert '6mm' in equivalent_forms('m6')
    assert '6 mm' in equivalent_forms('m 6')
    assert 'm6' in equivalent_forms('6mm')
    assert 'm12' in equivalent_forms('12 milimetros')
    assert '10mm' in equivalent_forms('M10')
    assert equivalent_forms('m7') == ()
    assert equivalent_forms('m14') == ()
    assert equivalent_forms('7mm') == ()
    assert equivalent_forms(6) == ()

def test_transformed_queries_context_and_guards():
    assert 'parafuso 6mm' in transformed_queries('parafuso m6')
    assert 'parafuso m6' in transformed_queries('parafuso 6 mm')
    assert 'porca 8mm' in transformed_queries('porca m8')
    assert transformed_queries('m6') == ()
    assert transformed_queries('parafuso m7') == ()
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_rescue_only_when_and_empty_and_capped():
    index = TinyIndex()
    for i in range(30):
        index.register('syn', f'rep-{i}', title='parafuso parafuso parafuso', body='parafuso registro')
    index.register('syn', 'target', title='registro', body='6mm parafuso lote')
    hits = search_screw_thread_equivalence(index, 'parafuso m6', limit=10)
    rescued = [h for h in hits if h['screw_thread_equivalence']]
    assert [h['id'] for h in rescued] == ['target']
    assert rescued[0]['transformed_query'] == 'parafuso 6mm'
    assert len(rescued) <= 10 * 3 // 10
    hits2 = search_screw_thread_equivalence(index, 'parafuso 6mm', limit=10)
    assert not any((h['screw_thread_equivalence'] for h in hits2))
    assert all((h['transformed_query'] is None for h in hits2))

def test_gate_passes():
    report = run_gate()
    assert report['pass'], report
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print(f'{len(tests)}/{len(tests)} passed')
