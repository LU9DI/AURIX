"""Tests fishing hook size. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_fishing_hook_size_equivalence.py"""
from aurix.fishing_hook_size_equivalence import equivalent_query, search_with_fishing_hook_size_rescue

def test_both_directions():
    assert equivalent_query('anzol pesca n6') == 'anzol pesca numero seis'
    assert equivalent_query('anzol pesca numero seis') == 'anzol pesca n6'
    assert equivalent_query('anzol n10') == 'anzol numero dez'
    assert equivalent_query('anzois numero quatorze') == 'anzois n14'
    assert equivalent_query('n2 anzol') == 'numero dois anzol'
    assert equivalent_query('ANZOL PESCA N8') == 'anzol pesca numero oito'
    assert equivalent_query('anzol pescaria número doze') == 'anzol pescaria n12'
    assert equivalent_query('pesca numero quatro') == 'pesca n4'

def test_refusals_no_snap():
    for q in ('n6', 'numero seis', 'anzol pesca n1', 'anzol pesca n3', 'anzol pesca n16', 'anzol pesca numero tres', 'anzol pesca numero um', 'anzol pesca n 6', 'anzol pesca 6', 'anzol pesca numero', 'anzol pesca n', 'anzol pesca n6 n8', 'anzol pesca n6 numero oito', 'anzol n6 preco', 'telefone anzol numero seis', 'dois anzois pesca n6', 'anzol pesca seis', 'tatuagem anzol numero seis', 'anzol pesca', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'anzol pesca numero seis' else []
    out = search_with_fishing_hook_size_rescue(search, 'anzol pesca n6', 10)
    assert len(out) == 3
    assert all((r['fishing_hook_size_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'anzol pesca numero seis' for r in out))
    assert calls[1] == ('anzol pesca numero seis', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_fishing_hook_size_rescue(lambda q, lim: original, 'anzol pesca n6', 10)
    assert out is original
    assert 'fishing_hook_size_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
