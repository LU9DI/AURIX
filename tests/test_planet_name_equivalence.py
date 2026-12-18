"""Tests planet name. pytest absent in VM (declared);
manual harness: PYTHONPATH=. python3 tests/test_planet_name_equivalence.py"""
from aurix.planet_name_equivalence import equivalent_query, search_with_planet_name_rescue

def test_both_directions():
    assert equivalent_query('planeta marte') == 'planeta mars'
    assert equivalent_query('planet mars') == 'planet marte'
    assert equivalent_query('planeta mercurio') == 'planeta mercury'
    assert equivalent_query('planeta mercury') == 'planeta mercurio'
    assert equivalent_query('orbita terra') == 'orbita earth'
    assert equivalent_query('orbit earth') == 'orbit terra'
    assert equivalent_query('planeta saturno') == 'planeta saturn'
    assert equivalent_query('planeta uranus') == 'planeta urano'
    assert equivalent_query('planeta netuno') == 'planeta neptune'
    assert equivalent_query('PLANETA MARTE') == 'planeta mars'
    assert equivalent_query('planeta mercúrio') == 'planeta mercury'

def test_refusals_no_snap():
    for q in ('marte', 'mars', 'planeta venus', 'planeta jupiter', 'planeta plutao', 'planet pluto', 'planeta marte saturno', 'planeta marte mars', 'planeta marte 2026', 'planeta mercurio termometro', 'planeta terra solo', 'planeta saturno carro', 'planeta urano uranio', 'planeta marte deus', 'planeta marte horoscopo', 'planeta', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'planeta mars' else []
    out = search_with_planet_name_rescue(search, 'planeta marte', 10)
    assert len(out) == 3 and all((r['planet_name_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'planeta mars' for r in out))
    assert calls[1] == ('planeta mars', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_planet_name_rescue(lambda q, lim: original, 'planeta marte', 10)
    assert out is original and 'planet_name_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
