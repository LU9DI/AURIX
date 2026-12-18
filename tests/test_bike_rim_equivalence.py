"""Tests for bike-rim equivalence (manual harness;
pytest absent in staging VM, declared)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aurix.bike_rim_equivalence import equivalent_forms, transformed_queries, search_bike_rim_equivalence
from aurix.evaluation.bike_rim_equivalence import GUARD_QUERIES, TinyIndex, run_gate

def test_equivalent_forms_closed_table():
    assert '700c' in equivalent_forms('aro 29')
    assert 'aro 29' in equivalent_forms('700c')
    assert '650b' in equivalent_forms('aro 27,5')
    assert 'aro 27 5' in equivalent_forms('650 b')
    assert '700c' in equivalent_forms('29 polegadas')
    assert equivalent_forms('aro 28') == ()
    assert equivalent_forms('aro 26') == ()
    assert equivalent_forms('650c') == ()
    assert equivalent_forms('622') == ()
    assert equivalent_forms(29) == ()

def test_transformed_queries_context_and_guards():
    assert 'pneu 700c' in transformed_queries('pneu aro 29')
    assert 'pneu aro 29' in transformed_queries('pneu 700c')
    assert 'roda 650b' in transformed_queries('roda aro 27.5')
    assert 'bicicleta aro 27 5' in transformed_queries('bicicleta 650b')
    assert transformed_queries('aro 29') == ()
    assert transformed_queries('pneu aro 28') == ()
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_rescue_only_when_and_empty_and_capped():
    index = TinyIndex()
    for i in range(30):
        index.register('syn', f'rep-{i}', title='pneu pneu pneu', body='pneu registro')
    index.register('syn', 'target', title='registro', body='700c pneu lote')
    hits = search_bike_rim_equivalence(index, 'pneu aro 29', limit=10)
    rescued = [h for h in hits if h['bike_rim_equivalence']]
    assert [h['id'] for h in rescued] == ['target']
    assert rescued[0]['transformed_query'] == 'pneu 700c'
    assert len(rescued) <= 10 * 3 // 10
    hits2 = search_bike_rim_equivalence(index, 'pneu 700c', limit=10)
    assert not any((h['bike_rim_equivalence'] for h in hits2))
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
