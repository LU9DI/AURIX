"""Tests resistor color code. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_resistor_color_code_equivalence.py"""
from aurix.resistor_color_code_equivalence import equivalent_query, search_with_resistor_color_code_rescue

def test_both_directions():
    assert equivalent_query('resistor 220 ohms') == 'resistor vermelho vermelho marrom'
    assert equivalent_query('resistor vermelho vermelho marrom') == 'resistor 220 ohms'
    assert equivalent_query('resistor 10 ohm') == 'resistor marrom preto preto'
    assert equivalent_query('resistores amarelo roxo marrom') == 'resistores 470 ohms'
    assert equivalent_query('RESISTOR 1000 OHMS') == 'resistor marrom preto vermelho'
    assert equivalent_query('47 ohms resistor') == 'amarelo violeta preto resistor'

def test_refusals_no_snap():
    for q in ('220 ohms', 'vermelho vermelho marrom', 'resistor 11 ohms', 'resistor 2200 ohms', 'resistor 4,7 ohms', 'resistor 1k ohms', 'resistor vermelho vermelho vermelho', 'resistor vermelho vermelho', 'resistor vermelho vermelho marrom dourado', 'resistor 220', 'resistor ohms', 'resistor 220 ohms vermelho vermelho marrom', 'resistor 220 ohms preco', 'tinta resistor vermelho vermelho marrom', 'dois resistores 220 ohms', '2 resistores 220 ohms', 'resistor vermelho', 'led resistor 220 ohms', 'resistor', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'resistor vermelho vermelho marrom' else []
    out = search_with_resistor_color_code_rescue(search, 'resistor 220 ohms', 10)
    assert len(out) == 3
    assert all((r['resistor_color_code_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'resistor vermelho vermelho marrom' for r in out))
    assert calls[1] == ('resistor vermelho vermelho marrom', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_resistor_color_code_rescue(lambda q, lim: original, 'resistor 220 ohms', 10)
    assert out is original
    assert 'resistor_color_code_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
