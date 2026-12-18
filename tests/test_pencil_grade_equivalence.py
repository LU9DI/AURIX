"""Tests pencil grade. pytest absent in VM (declared);
manual harness:
PYTHONPATH=. python3 tests/test_pencil_grade_equivalence.py"""
from aurix.pencil_grade_equivalence import equivalent_query, search_with_pencil_grade_rescue

def test_both_directions():
    assert equivalent_query('lapis 2b') == 'lapis dois be'
    assert equivalent_query('lapis dois be') == 'lapis 2b'
    assert equivalent_query('grafite lapis hb') == 'grafite lapis aga be'
    assert equivalent_query('desenho aga be') == 'desenho hb'
    assert equivalent_query('6b esboco') == 'seis be esboco'
    assert equivalent_query('LAPIS 2H') == 'lapis dois aga'
    assert equivalent_query('lápis efe') == 'lapis f'
    assert equivalent_query('lapiseira be') == 'lapiseira b'

def test_refusals_no_snap():
    for q in ('2b', 'dois be', 'lapis 3b', 'lapis 8b', 'lapis 9h', 'lapis dois b', 'lapis 2 be', 'lapis aga b', 'lapis tres be', 'lapis 2b 4b', 'lapis 2b seis be', 'vitamina lapis 2b', 'hepatite lapis b', 'lapis 2b preco', 'exame lapis seis be', 'tipo lapis b', 'dois lapis 2b', 'lapis be be', 'lapis', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'lapis dois be' else []
    out = search_with_pencil_grade_rescue(search, 'lapis 2b', 10)
    assert len(out) == 3
    assert all((r['pencil_grade_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'lapis dois be' for r in out))
    assert calls[1] == ('lapis dois be', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_pencil_grade_rescue(lambda q, lim: original, 'lapis 2b', 10)
    assert out is original
    assert 'pencil_grade_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
