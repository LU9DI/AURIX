"""Tests fire-extinguisher class. pytest absent
in VM (declared); manual harness:
PYTHONPATH=. python3 tests/test_fire_extinguisher_class_equivalence.py"""
from aurix.fire_extinguisher_class_equivalence import equivalent_query, search_with_fire_extinguisher_class_rescue

def test_both_directions():
    assert equivalent_query('extintor classe b') == 'extintor inflamaveis'
    assert equivalent_query('extintor inflamaveis') == 'extintor classe b'
    assert equivalent_query('extintor elétricos') == 'extintor classe c'
    assert equivalent_query('INCÊNDIO CLASSE K') == 'incendio gorduras'
    assert equivalent_query('fogo solidos') == 'fogo classe a'
    assert equivalent_query('combate classe d') == 'combate metais'

def test_refusals_no_snap():
    for q in ('classe b', 'inflamaveis', 'recarga classe b', 'recarga inflamaveis', 'extintor classe e', 'extintor classe f', 'extintor classe', 'extintor inflamavel', 'extintor liquidos', 'extintor oleo', 'extintor classe 1', 'extintor classe um', 'extintor classe a classe b', 'extintor classe a solidos', 'preco extintor classe b', 'extintor inflamaveis loja', 'comprar extintor eletricos', 'extintor classe c carro', 'casa fogo classe a', 'promocao extintor gorduras', 'extintor', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'extintor inflamaveis' else []
    out = search_with_fire_extinguisher_class_rescue(search, 'extintor classe b', 10)
    assert len(out) == 3
    assert all((r['fire_extinguisher_class_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'extintor inflamaveis' for r in out))
    assert calls[1] == ('extintor inflamaveis', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_fire_extinguisher_class_rescue(lambda q, lim: original, 'extintor classe b', 10)
    assert out is original
    assert 'fire_extinguisher_class_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
