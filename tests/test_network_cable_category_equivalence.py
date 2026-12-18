"""Tests network cable category. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_network_cable_category_equivalence.py"""
from aurix.network_cable_category_equivalence import equivalent_query, search_with_network_cable_category_rescue

def test_both_directions():
    assert equivalent_query('cabo de rede cat6') == 'cabo de rede 250 mhz'
    assert equivalent_query('cabo de rede 250 mhz') == 'cabo de rede cat6'
    assert equivalent_query('cabo categoria 6a') == 'cabo 500 mhz'
    assert equivalent_query('ethernet cat 5e') == 'ethernet 100 mhz'
    assert equivalent_query('CABO CAT8') == 'cabo 2000 mhz'
    assert equivalent_query('600mhz cabeamento') == 'cat7 cabeamento'

def test_refusals_no_snap():
    for q in ('cat6', '250 mhz', 'cabo de rede cat5', 'cabo de rede cat6b', 'cabo de rede cat7a', 'cabo de rede cat8.1', 'cabo de rede cat9', 'cabo de rede 125 mhz', 'cabo de rede 300 mhz', 'cabo de rede 2 ghz', 'cabo de rede cat6 250 mhz', 'cabo de rede cat6 cat7', 'cabo de rede cat6 preco', 'wifi cabo de rede cat6', 'dois cabos cat6', '2 cabos cat6', 'cabo de rede 250', 'fibra cabo cat6', 'cabo', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'cabo de rede 250 mhz' else []
    out = search_with_network_cable_category_rescue(search, 'cabo de rede cat6', 10)
    assert len(out) == 3
    assert all((r['network_cable_category_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'cabo de rede 250 mhz' for r in out))
    assert calls[1] == ('cabo de rede 250 mhz', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_network_cable_category_rescue(lambda q, lim: original, 'cabo de rede cat6', 10)
    assert out is original
    assert 'network_cable_category_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
