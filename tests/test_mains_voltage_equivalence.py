"""Tests for mains-voltage equivalence (manual harness;
pytest absent in staging VM, declared)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aurix.mains_voltage_equivalence import equivalent_forms, transformed_queries, search_mains_voltage_equivalence
from aurix.evaluation.mains_voltage_equivalence import GUARD_QUERIES, TinyIndex, run_gate

def test_equivalent_forms_closed_table():
    assert '127v' in equivalent_forms('110v')
    assert '110 volts' in equivalent_forms('127v')
    assert 'bivolt' in equivalent_forms('110/220v')
    assert '127 220v' in equivalent_forms('bivolt')
    assert equivalent_forms('220v') == ()
    assert equivalent_forms('115v') == ()
    assert equivalent_forms('geladeira') == ()
    assert equivalent_forms(110) == ()

def test_transformed_queries_context_and_guards():
    assert 'geladeira 127v' in transformed_queries('geladeira 110v')
    assert 'geladeira bivolt' in transformed_queries('geladeira 110/220v')
    assert 'geladeira 110 220v' in transformed_queries('geladeira bivolt')
    assert transformed_queries('110v') == ()
    assert transformed_queries('geladeira 220v') == ()
    for q in GUARD_QUERIES:
        assert transformed_queries(q) == (), q

def test_rescue_only_when_and_empty_and_capped():
    index = TinyIndex()
    for i in range(30):
        index.register('syn', f'rep-{i}', title='geladeira geladeira geladeira', body='geladeira registro')
    index.register('syn', 'target', title='registro', body='127v geladeira lote')
    hits = search_mains_voltage_equivalence(index, 'geladeira 110v', limit=10)
    rescued = [h for h in hits if h['mains_voltage_equivalence']]
    assert [h['id'] for h in rescued] == ['target']
    assert rescued[0]['transformed_query'] == 'geladeira 127v'
    assert len(rescued) <= 10 * 3 // 10
    hits2 = search_mains_voltage_equivalence(index, 'geladeira 127v', limit=10)
    assert not any((h['mains_voltage_equivalence'] for h in hits2))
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
