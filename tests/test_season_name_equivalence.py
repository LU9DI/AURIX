"""Tests season name. pytest absent in VM (declared);
manual harness: PYTHONPATH=. python3 tests/test_season_name_equivalence.py"""
from aurix.season_name_equivalence import equivalent_query, search_with_season_name_rescue

def test_both_directions():
    assert equivalent_query('estacao primavera') == 'estacao spring'
    assert equivalent_query('season spring') == 'season primavera'
    assert equivalent_query('estacao verao') == 'estacao summer'
    assert equivalent_query('estacao summer') == 'estacao verao'
    assert equivalent_query('clima outono') == 'clima autumn'
    assert equivalent_query('clima autumn') == 'clima outono'
    assert equivalent_query('estacao inverno') == 'estacao winter'
    assert equivalent_query('estacao winter') == 'estacao inverno'
    assert equivalent_query('ESTACAO PRIMAVERA') == 'estacao spring'
    assert equivalent_query('estação verão') == 'estacao summer'

def test_refusals_no_snap():
    for q in ('primavera', 'spring', 'estacao fall', 'season queda', 'estacao estio', 'season spring mola', 'estacao primavera verao', 'estacao primavera spring', 'estacao primavera 2026', 'estacao spring fonte', 'season winter temporada', 'estacao verao colecao', 'estacao inverno hotel', 'clima outono moda', 'estacao primavera marca', 'estacao', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'estacao spring' else []
    out = search_with_season_name_rescue(search, 'estacao primavera', 10)
    assert len(out) == 3 and all((r['season_name_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'estacao spring' for r in out))
    assert calls[1] == ('estacao spring', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_season_name_rescue(lambda q, lim: original, 'estacao primavera', 10)
    assert out is original and 'season_name_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
