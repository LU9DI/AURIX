"""Tests pizza diameter. pytest absent in VM (declared);
manual harness:
PYTHONPATH=. python3 tests/test_pizza_diameter_equivalence.py"""
from aurix.pizza_diameter_equivalence import equivalent_query, search_with_pizza_diameter_rescue

def test_both_directions():
    assert equivalent_query('pizza 35 cm') == 'pizza trinta e cinco centimetros'
    assert equivalent_query('pizza trinta e cinco centimetros') == 'pizza 35 cm'
    assert equivalent_query('pizzaria forno 20 cm') == 'pizzaria forno vinte centimetros'
    assert equivalent_query('pizzaria forno quarenta e cinco centimetros') == 'pizzaria forno 45 cm'
    assert equivalent_query('25 cm pizza') == 'vinte e cinco centimetros pizza'
    assert equivalent_query('PIZZA 40 CM') == 'pizza quarenta centimetros'
    assert equivalent_query('pizza trinta centímetros') == 'pizza 30 cm'

def test_refusals_no_snap():
    for q in ('30 cm', 'trinta centimetros', 'pizza 28 cm', 'pizza 50 cm', 'pizza vinte e oito centimetros', 'pizza trinta cm', 'pizza 30 centimetros', 'pizza 30', 'pizza trinta', 'pizza 30 cm 40 cm', 'pizza 30 cm trinta centimetros', 'tela pizza 30 cm', 'pizza 30 cm preco', 'foto pizza trinta centimetros', 'colchao pizza 40 cm', 'pizza cm', 'pizza cinco centimetros', 'pizza', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'pizza trinta e cinco centimetros' else []
    out = search_with_pizza_diameter_rescue(search, 'pizza 35 cm', 10)
    assert len(out) == 3
    assert all((r['pizza_diameter_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'pizza trinta e cinco centimetros' for r in out))
    assert calls[1] == ('pizza trinta e cinco centimetros', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_pizza_diameter_rescue(lambda q, lim: original, 'pizza 35 cm', 10)
    assert out is original
    assert 'pizza_diameter_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
