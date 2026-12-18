"""Tests selective-collection colour. pytest absent
in VM (declared); manual harness:
PYTHONPATH=. python3 tests/test_selective_collection_color_equivalence.py"""
from aurix.selective_collection_color_equivalence import equivalent_query, search_with_selective_collection_rescue

def test_both_directions():
    assert equivalent_query('coleta seletiva azul') == 'coleta seletiva papel'
    assert equivalent_query('coleta seletiva papel') == 'coleta seletiva azul'
    assert equivalent_query('lixeira plástico') == 'lixeira vermelho'
    assert equivalent_query('RECICLAGEM CINZA') == 'reciclagem geral'
    assert equivalent_query('coleta seletiva saude') == 'coleta seletiva branco'
    assert equivalent_query('lixeira laranja') == 'lixeira perigoso'
    assert equivalent_query('reciclagem radioativo') == 'reciclagem roxo'

def test_refusals_no_snap():
    for q in ('azul', 'papel', 'descarte azul', 'descarte papel', 'coleta seletiva papelao', 'coleta seletiva organicos', 'coleta seletiva vermelha', 'lixeira branca', 'coleta seletiva rosa', 'coleta seletiva bege', 'coleta seletiva 1', 'coleta seletiva um', 'coleta seletiva azul verde', 'coleta seletiva azul papel', 'lixeira azul tinta', 'preco coleta seletiva papel', 'coleta seletiva verde parede', 'vestido lixeira vermelho', 'coleta seletiva vidro loja', 'camiseta reciclagem amarelo', 'coleta seletiva', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'coleta seletiva papel' else []
    out = search_with_selective_collection_rescue(search, 'coleta seletiva azul', 10)
    assert len(out) == 3
    assert all((r['selective_collection_color_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'coleta seletiva papel' for r in out))
    assert calls[1] == ('coleta seletiva papel', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_selective_collection_rescue(lambda q, lim: original, 'coleta seletiva azul', 10)
    assert out is original
    assert 'selective_collection_color_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
