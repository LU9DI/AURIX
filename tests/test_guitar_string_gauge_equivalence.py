"""Tests guitar string gauge. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_guitar_string_gauge_equivalence.py"""
from aurix.guitar_string_gauge_equivalence import equivalent_query, search_with_guitar_string_gauge_rescue

def test_both_directions():
    assert equivalent_query('corda 010') == 'corda zero dez'
    assert equivalent_query('corda zero dez') == 'corda 010'
    assert equivalent_query('encordoamento guitarra 009') == 'encordoamento guitarra zero nove'
    assert equivalent_query('violao zero doze') == 'violao 012'
    assert equivalent_query('014 cordas') == 'zero quatorze cordas'
    assert equivalent_query('CORDA 008') == 'corda zero oito'
    assert equivalent_query('violão zero treze') == 'violao 013'
    assert equivalent_query('guitarra zero onze') == 'guitarra 011'

def test_refusals_no_snap():
    for q in ('010', 'zero dez', 'corda 007', 'corda 015', 'corda 010-046', 'corda zero 10', 'corda 0 dez', 'corda zero catorze', 'corda zero', 'corda 010 011', 'corda 010 zero onze', 'arma corda 010', 'espingarda corda zero dez', 'corda 010 preco', 'telefone corda zero dez', 'duas cordas 010', 'corda dez', 'corda zero dez zero onze', 'corda', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'corda zero dez' else []
    out = search_with_guitar_string_gauge_rescue(search, 'corda 010', 10)
    assert len(out) == 3
    assert all((r['guitar_string_gauge_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'corda zero dez' for r in out))
    assert calls[1] == ('corda zero dez', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_guitar_string_gauge_rescue(lambda q, lim: original, 'corda 010', 10)
    assert out is original
    assert 'guitar_string_gauge_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
