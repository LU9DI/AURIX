"""Tests engine oil viscosity. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_engine_oil_viscosity_equivalence.py"""
from aurix.engine_oil_viscosity_equivalence import equivalent_query, search_with_engine_oil_viscosity_rescue

def test_both_directions():
    assert equivalent_query('oleo motor 5w30') == 'oleo motor cinco w trinta'
    assert equivalent_query('oleo motor cinco w trinta') == 'oleo motor 5w30'
    assert equivalent_query('oleo sintetico 0w20') == 'oleo sintetico zero w vinte'
    assert equivalent_query('lubrificantes vinte w cinquenta') == 'lubrificantes 20w50'
    assert equivalent_query('15w40 oleo') == 'quinze w quarenta oleo'
    assert equivalent_query('ÓLEO MOTOR 10W40') == 'oleo motor dez w quarenta'
    assert equivalent_query('semissintetico cinco w vinte') == 'semissintetico 5w20'
    assert equivalent_query('motores 10w30') == 'motores dez w trinta'

def test_refusals_no_snap():
    for q in ('5w30', 'cinco w trinta', 'oleo motor 5w50', 'oleo motor 0w40', 'oleo motor 25w60', 'oleo motor seis w trinta', 'oleo motor zero w quarenta', 'oleo motor 5 w 30', 'oleo motor 5w', 'oleo motor w30', 'oleo motor 5w30 10w40', 'oleo motor 5w30 dez w quarenta', 'oleo motor 5w30 preco', 'telefone oleo cinco w trinta', 'dois oleos 5w30', 'oleo motor cinco', 'azeite oleo cinco w trinta', 'oleo motor w', 'oleo motor', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'oleo motor cinco w trinta' else []
    out = search_with_engine_oil_viscosity_rescue(search, 'oleo motor 5w30', 10)
    assert len(out) == 3
    assert all((r['engine_oil_viscosity_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'oleo motor cinco w trinta' for r in out))
    assert calls[1] == ('oleo motor cinco w trinta', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_engine_oil_viscosity_rescue(lambda q, lim: original, 'oleo motor 5w30', 10)
    assert out is original
    assert 'engine_oil_viscosity_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
