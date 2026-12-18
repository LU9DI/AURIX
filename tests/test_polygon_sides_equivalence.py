"""Tests polygon sides. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_polygon_sides_equivalence.py"""
from aurix.polygon_sides_equivalence import equivalent_query, search_with_polygon_sides_rescue

def test_both_directions():
    assert equivalent_query('poligono 5 lados') == 'poligono pentagono'
    assert equivalent_query('poligono pentagono') == 'poligono 5 lados'
    assert equivalent_query('figura triângulo') == 'figura 3 lados'
    assert equivalent_query('GEOMETRIA 10 LADOS') == 'geometria decagono'
    assert equivalent_query('polígono octógono') == 'poligono 8 lados'
    assert equivalent_query('figura 4 lados') == 'figura quadrilatero'

def test_refusals_no_snap():
    for q in ('5 lados', 'pentagono', 'desenho 5 lados', 'desenho pentagono', 'poligono 11 lados', 'poligono 2 lados', 'poligono 1 lados', 'poligono lados', 'poligono cinco lados', 'poligono quadrado', 'poligono circulo', 'figura triangulos', 'poligono 5 lados pentagono', 'poligono 5 lados 6 lados', 'poligono pentagono hexagono', 'preco poligono pentagono', 'placa octogono figura', 'pentagono eua poligono', 'comprar figura hexagono', 'loja poligono 8 lados', 'promocao geometria decagono', 'poligono', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'poligono pentagono' else []
    out = search_with_polygon_sides_rescue(search, 'poligono 5 lados', 10)
    assert len(out) == 3
    assert all((r['polygon_sides_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'poligono pentagono' for r in out))
    assert calls[1] == ('poligono pentagono', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_polygon_sides_rescue(lambda q, lim: original, 'poligono 5 lados', 10)
    assert out is original
    assert 'polygon_sides_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
