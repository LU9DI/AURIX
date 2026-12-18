"""Tests age rating. pytest absent in VM (declared);
manual harness: PYTHONPATH=. python3 tests/test_age_rating_equivalence.py"""
from aurix.age_rating_equivalence import equivalent_query, search_with_age_rating_rescue

def test_both_directions():
    assert equivalent_query('filme classificacao 12') == 'filme classificacao doze anos'
    assert equivalent_query('filme classificacao doze anos') == 'filme classificacao 12'
    assert equivalent_query('classificacao indicativa l') == 'classificacao indicativa livre'
    assert equivalent_query('classificacao indicativa livre') == 'classificacao indicativa l'
    assert equivalent_query('serie catorze anos') == 'serie 14'
    assert equivalent_query('cinema 14 classificacao') == 'cinema quatorze anos classificacao'
    assert equivalent_query('FILME CLASSIFICAÇÃO 18') == 'filme classificacao dezoito anos'
    assert equivalent_query('streaming dezesseis anos') == 'streaming 16'

def test_refusals_no_snap():
    for q in ('12', 'doze anos', 'filme classificacao 8', 'filme classificacao 11', 'filme classificacao 13', 'filme classificacao 20', 'filme classificacao doze', 'filme classificacao 12 anos', 'filme classificacao livres', 'filme classificacao 12 doze anos', 'filme classificacao 12 16', 'filme classificacao livre doze anos', 'concurso classificacao 12', 'filme classificacao 12 ingresso', 'aniversario doze anos filme', 'idade doze anos classificacao', 'futebol classificacao livre', 'classificacao', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'filme classificacao doze anos' else []
    out = search_with_age_rating_rescue(search, 'filme classificacao 12', 10)
    assert len(out) == 3 and all((r['age_rating_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'filme classificacao doze anos' for r in out))
    assert calls[1] == ('filme classificacao doze anos', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_age_rating_rescue(lambda q, lim: original, 'filme classificacao 12', 10)
    assert out is original and 'age_rating_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
