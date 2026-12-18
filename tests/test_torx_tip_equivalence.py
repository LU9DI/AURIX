"""Tests Torx tip. pytest absent in VM (declared);
manual harness:
PYTHONPATH=. python3 tests/test_torx_tip_equivalence.py"""
from aurix.torx_tip_equivalence import equivalent_query, search_with_torx_tip_rescue

def test_both_directions():
    assert equivalent_query('chave t25') == 'chave torx vinte e cinco'
    assert equivalent_query('chave torx vinte e cinco') == 'chave t25'
    assert equivalent_query('ponta t10') == 'ponta torx dez'
    assert equivalent_query('bits torx cinquenta') == 'bits t50'
    assert equivalent_query('t27 chave') == 'torx vinte e sete chave'
    assert equivalent_query('CHAVE T40') == 'chave torx quarenta'
    assert equivalent_query('parafusadeira torx quinze') == 'parafusadeira t15'
    assert equivalent_query('parafusos t20') == 'parafusos torx vinte'

def test_refusals_no_snap():
    for q in ('t25', 'torx vinte e cinco', 'chave t8', 'chave t35', 'chave t45', 'chave t55', 'chave torx oito', 'chave torx trinta e cinco', 'chave t 25', 'chave torx 25', 'chave t25 t30', 'chave t25 torx trinta', 'chave t25 preco', 'telefone chave torx vinte e cinco', 'duas chaves t25', 'camiseta chave t25', 'chave torx', 'chave t', 'chave t25x', 'chave', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'chave torx vinte e cinco' else []
    out = search_with_torx_tip_rescue(search, 'chave t25', 10)
    assert len(out) == 3
    assert all((r['torx_tip_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'chave torx vinte e cinco' for r in out))
    assert calls[1] == ('chave torx vinte e cinco', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_torx_tip_rescue(lambda q, lim: original, 'chave t25', 10)
    assert out is original
    assert 'torx_tip_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
