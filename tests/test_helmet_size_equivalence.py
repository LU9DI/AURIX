"""Tests for helmet-size equivalence (manual harness;
pytest absent in staging VM, declared)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aurix.helmet_size_equivalence import equivalent_forms, transformed_queries, search_helmet_size_equivalence
from aurix.evaluation.helmet_size_equivalence import GUARD_QUERIES, TinyIndex, run_gate

def test_equivalent_forms_closed_table():
    assert 'm' in equivalent_forms('58')
    assert 'tamanho m' in equivalent_forms('58')
    assert '58' in equivalent_forms('m')
    assert '62' in equivalent_forms('tamanho GG')
    assert 'gg' in equivalent_forms('tam gg')
    assert equivalent_forms('54') == ()
    assert equivalent_forms('57') == ()
    assert equivalent_forms('pp') == ()
    assert equivalent_forms(58) == ()

def test_transformed_queries_context_and_guards():
    assert 'capacete m' in transformed_queries('capacete 58')
    assert 'capacete 58' in transformed_queries('capacete tamanho M')
    assert 'moto 62' in transformed_queries('moto gg')
    assert transformed_queries('58') == ()
    assert transformed_queries('capacete 57') == ()
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_rescue_only_when_and_empty_and_capped():
    index = TinyIndex()
    for i in range(30):
        index.register('syn', f'rep-{i}', title='capacete capacete capacete', body='capacete registro')
    index.register('syn', 'target', title='registro', body='m capacete lote')
    hits = search_helmet_size_equivalence(index, 'capacete 58', limit=10)
    rescued = [h for h in hits if h['helmet_size_equivalence']]
    assert [h['id'] for h in rescued] == ['target']
    assert rescued[0]['transformed_query'] == 'capacete m'
    assert len(rescued) <= 10 * 3 // 10
    hits2 = search_helmet_size_equivalence(index, 'capacete m', limit=10)
    assert not any((h['helmet_size_equivalence'] for h in hits2))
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
