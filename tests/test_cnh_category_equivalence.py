"""Tests CNH category. pytest absent in VM (declared);
manual harness: PYTHONPATH=. python3 tests/test_cnh_category_equivalence.py"""
from aurix.cnh_category_equivalence import equivalent_query, search_with_cnh_category_rescue

def test_both_directions():
    assert equivalent_query('cnh categoria b') == 'cnh automovel'
    assert equivalent_query('cnh automovel') == 'cnh categoria b'
    assert equivalent_query('carteira motorista categoria d') == 'carteira motorista onibus'
    assert equivalent_query('carteira motorista onibus') == 'carteira motorista categoria d'
    assert equivalent_query('habilitacao categoria acc cnh') == 'habilitacao ciclomotor cnh'
    assert equivalent_query('detran carreta') == 'detran categoria e'
    assert equivalent_query('CNH CATEGORIA A') == 'cnh motocicleta'
    assert equivalent_query('habilitação caminhão') == 'habilitacao categoria c'

def test_refusals_no_snap():
    for q in ('automovel', 'categoria b', 'cnh categoria f', 'cnh categoria ab', 'cnh categoria g', 'cnh motocicletas', 'cnh automoveis', 'cnh categoria b automovel', 'cnh categoria b categoria a', 'cnh automovel motocicleta', 'cnh categoria b 2026', 'comprar motocicleta cnh', 'cnh automovel aluguel', 'cnh categoria b preco', 'futebol categoria b cnh', 'cnh carreta oficina', 'categoria cnh automovel', 'cnh', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'cnh automovel' else []
    out = search_with_cnh_category_rescue(search, 'cnh categoria b', 10)
    assert len(out) == 3 and all((r['cnh_category_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'cnh automovel' for r in out))
    assert calls[1] == ('cnh automovel', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_cnh_category_rescue(lambda q, lim: original, 'cnh categoria b', 10)
    assert out is original and 'cnh_category_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
