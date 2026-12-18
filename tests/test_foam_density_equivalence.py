"""Tests foam density. pytest absent in VM (declared);
manual harness:
PYTHONPATH=. python3 tests/test_foam_density_equivalence.py"""
from aurix.foam_density_equivalence import equivalent_query, search_with_foam_density_rescue

def test_both_directions():
    assert equivalent_query('espuma d33') == 'espuma densidade trinta e tres'
    assert equivalent_query('espuma densidade trinta e tres') == 'espuma d33'
    assert equivalent_query('colchao espuma d20') == 'colchao espuma densidade vinte'
    assert equivalent_query('sofa densidade quarenta e cinco') == 'sofa d45'
    assert equivalent_query('d23 travesseiro') == 'densidade vinte e tres travesseiro'
    assert equivalent_query('ESPUMA D40') == 'espuma densidade quarenta'
    assert equivalent_query('espuma densidade vinte e três') == 'espuma d23'

def test_refusals_no_snap():
    for q in ('d33', 'densidade trinta e tres', 'espuma d30', 'espuma d50', 'espuma densidade trinta', 'espuma densidade 33', 'espuma 33', 'espuma d 33', 'espuma trinta e tres', 'espuma d33 d40', 'espuma d33 densidade quarenta', 'vitamina espuma d33', 'espuma d33 preco', 'exame espuma densidade quarenta', 'espuma densidade', 'sofa d35', 'espuma densidade cinco', 'espuma', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'espuma densidade trinta e tres' else []
    out = search_with_foam_density_rescue(search, 'espuma d33', 10)
    assert len(out) == 3
    assert all((r['foam_density_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'espuma densidade trinta e tres' for r in out))
    assert calls[1] == ('espuma densidade trinta e tres', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_foam_density_rescue(lambda q, lim: original, 'espuma d33', 10)
    assert out is original
    assert 'foam_density_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
