"""Tests ocean name. pytest absent in VM (declared);
manual harness: PYTHONPATH=. python3 tests/test_ocean_name_equivalence.py"""
from aurix.ocean_name_equivalence import equivalent_query, search_with_ocean_name_rescue

def test_both_directions():
    assert equivalent_query('oceano atlantico') == 'oceano atlantic'
    assert equivalent_query('ocean atlantic') == 'ocean atlantico'
    assert equivalent_query('oceano pacifico') == 'oceano pacific'
    assert equivalent_query('oceano pacific') == 'oceano pacifico'
    assert equivalent_query('oceano indico') == 'oceano indian'
    assert equivalent_query('oceano indian') == 'oceano indico'
    assert equivalent_query('mar artico') == 'mar arctic'
    assert equivalent_query('oceano antarctic') == 'oceano antartico'
    assert equivalent_query('OCEANO ATLANTICO') == 'oceano atlantic'
    assert equivalent_query('oceano atlântico') == 'oceano atlantic'

def test_refusals_no_snap():
    for q in ('atlantico', 'atlantic', 'oceano austral', 'ocean southern', 'oceano antartida', 'ocean antarctica', 'oceano atlantico pacifico', 'oceano atlantico atlantic', 'oceano atlantico 2026', 'oceano indico indiano', 'oceano indian lingua', 'oceano pacifico calmo', 'oceano atlantico hotel', 'oceano artico continente', 'oceano atlantico atlantida', 'oceano', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'oceano atlantic' else []
    out = search_with_ocean_name_rescue(search, 'oceano atlantico', 10)
    assert len(out) == 3 and all((r['ocean_name_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'oceano atlantic' for r in out))
    assert calls[1] == ('oceano atlantic', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_ocean_name_rescue(lambda q, lim: original, 'oceano atlantico', 10)
    assert out is original and 'ocean_name_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
