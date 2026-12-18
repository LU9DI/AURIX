"""Tests for hair-color equivalence (manual harness;
pytest absent in staging VM, declared)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aurix.hair_color_equivalence import equivalent_forms, transformed_queries, search_hair_color_equivalence
from aurix.evaluation.hair_color_equivalence import GUARD_QUERIES, TinyIndex, run_gate

def test_equivalent_forms_closed_table():
    assert 'loiro medio' in equivalent_forms('7.0')
    assert '7 0' in equivalent_forms('loiro medio')
    assert 'louro claro' in equivalent_forms('8,0')
    assert 'preto' in equivalent_forms('1.0')
    assert equivalent_forms('2.0') == ()
    assert equivalent_forms('7.1') == ()
    assert equivalent_forms('loiro') == ()
    assert equivalent_forms(7) == ()

def test_transformed_queries_context_and_guards():
    assert 'tintura loiro medio' in transformed_queries('tintura 7.0')
    assert 'tintura 7 0' in transformed_queries('tintura loiro médio')
    assert 'cabelo 9 0' in transformed_queries('cabelo louro muito claro')
    assert transformed_queries('7.0') == ()
    assert transformed_queries('tintura 2.0') == ()
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_rescue_only_when_and_empty_and_capped():
    index = TinyIndex()
    for i in range(30):
        index.register('syn', f'rep-{i}', title='tintura tintura tintura', body='tintura registro')
    index.register('syn', 'target', title='registro', body='loiro medio tintura lote')
    hits = search_hair_color_equivalence(index, 'tintura 7.0', limit=10)
    rescued = [h for h in hits if h['hair_color_equivalence']]
    assert [h['id'] for h in rescued] == ['target']
    assert rescued[0]['transformed_query'] == 'tintura loiro medio'
    assert len(rescued) <= 10 * 3 // 10
    hits2 = search_hair_color_equivalence(index, 'tintura loiro medio', limit=10)
    assert not any((h['hair_color_equivalence'] for h in hits2))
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
