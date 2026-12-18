"""Tests Beaufort wind. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_beaufort_wind_equivalence.py"""
from aurix.beaufort_wind_equivalence import equivalent_query, search_with_beaufort_wind_rescue

def test_both_directions():
    assert equivalent_query('escala beaufort vento fresco') == 'escala beaufort 6'
    assert equivalent_query('escala beaufort 6') == 'escala beaufort vento fresco'
    assert equivalent_query('beaufort furacão') == 'beaufort 12'
    assert equivalent_query('BEAUFORT CALMARIA') == 'beaufort 0'
    assert equivalent_query('beaufort 2') == 'beaufort brisa leve'
    assert equivalent_query('beaufort tempestade violenta') == 'beaufort 11'
    assert equivalent_query('beaufort 11') == 'beaufort tempestade violenta'
    assert equivalent_query('beaufort tempestade') == 'beaufort 10'

def test_refusals_no_snap():
    for q in ('vento fresco', '6', 'escala vento fresco', 'escala 6', 'beaufort brisa', 'beaufort vento', 'beaufort leve', 'beaufort forte', 'beaufort 13', 'beaufort -1', 'beaufort 6,5', 'beaufort 6.5', 'beaufort seis', 'beaufort vento fresco 6', 'beaufort calmaria aragem', 'beaufort furacao vitimas', 'seguro beaufort vendaval', 'beaufort tempestade preco', 'beaufort ventania destruicao', 'beaufort', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'escala beaufort 6' else []
    out = search_with_beaufort_wind_rescue(search, 'escala beaufort vento fresco', 10)
    assert len(out) == 3
    assert all((r['beaufort_wind_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'escala beaufort 6' for r in out))
    assert calls[1] == ('escala beaufort 6', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_beaufort_wind_rescue(lambda q, lim: original, 'escala beaufort vento fresco', 10)
    assert out is original
    assert 'beaufort_wind_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
