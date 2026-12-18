"""Tests rebar gauge. pytest absent in VM (declared);
manual harness:
PYTHONPATH=. python3 tests/test_rebar_gauge_equivalence.py"""
from aurix.rebar_gauge_equivalence import equivalent_query, search_with_rebar_gauge_rescue

def test_both_directions():
    assert equivalent_query('vergalhao 10 mm') == 'vergalhao 3/8 polegada'
    assert equivalent_query('vergalhao 3/8 polegada') == 'vergalhao 10 mm'
    assert equivalent_query('vergalhao 10mm') == 'vergalhao 3/8 polegada'
    assert equivalent_query('barra 6,3 mm') == 'barra 1/4 polegada'
    assert equivalent_query('barra 6.3 mm') == 'barra 1/4 polegada'
    assert equivalent_query('ferro 1/2 pol') == 'ferro 12,5 mm'
    assert equivalent_query('VERGALHAO 25 MM') == 'vergalhao 1 polegada'
    assert equivalent_query('aco 1 polegada') == 'aco 25 mm'

def test_refusals_no_snap():
    for q in ('10 mm', '3/8 polegada', 'vergalhao 9 mm', 'vergalhao 14 mm', 'vergalhao 32 mm', 'vergalhao 6,30 mm', 'vergalhao 1/3 polegada', 'vergalhao 7/8 polegada', 'vergalhao 2/4 polegada', 'vergalhao 3/8', 'vergalhao 10', 'vergalhao 10 mm 16 mm', 'vergalhao 10 mm 5/8 polegada', 'vergalhao 10 mm preco', 'cano vergalhao 3/8 polegada', 'duas barras 10 mm', 'camiseta vergalhao 10 mm', 'vergalhao polegada', 'vergalhao mm', 'vergalhao', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'vergalhao 3/8 polegada' else []
    out = search_with_rebar_gauge_rescue(search, 'vergalhao 10 mm', 10)
    assert len(out) == 3
    assert all((r['rebar_gauge_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'vergalhao 3/8 polegada' for r in out))
    assert calls[1] == ('vergalhao 3/8 polegada', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_rebar_gauge_rescue(lambda q, lim: original, 'vergalhao 10 mm', 10)
    assert out is original
    assert 'rebar_gauge_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
