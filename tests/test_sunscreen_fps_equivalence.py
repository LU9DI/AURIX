"""Tests sunscreen FPS. pytest absent in VM (declared);
manual harness: PYTHONPATH=. python3 tests/test_sunscreen_fps_equivalence.py"""
from aurix.sunscreen_fps_equivalence import equivalent_query, search_with_sunscreen_fps_rescue

def test_both_directions():
    assert equivalent_query('protetor solar fps 30') == 'protetor solar fator trinta'
    assert equivalent_query('protetor solar fator trinta') == 'protetor solar fps 30'
    assert equivalent_query('filtro pele fps 15') == 'filtro pele fator quinze'
    assert equivalent_query('filtro pele fator cem') == 'filtro pele fps 100'
    assert equivalent_query('solar fps 70 protetor') == 'solar fator setenta protetor'
    assert equivalent_query('PROTETOR SOLAR FPS 50') == 'protetor solar fator cinquenta'
    assert equivalent_query('bronzeador fator sessenta') == 'bronzeador fps 60'

def test_refusals_no_snap():
    for q in ('fps 30', 'fator trinta', 'protetor solar fps 8', 'protetor solar fps 20', 'protetor solar fps 40', 'protetor solar fps 90', 'protetor solar fator vinte', 'protetor solar fps trinta', 'protetor solar fator 30', 'protetor solar 30', 'protetor solar trinta', 'protetor solar fps 30 fator cinquenta', 'protetor solar fps 30 fps 50', 'jogo video fps 30 protetor', 'protetor solar fps 30 preco', 'aniversario fator trinta protetor', 'temperatura graus protetor fps 30', 'protetor', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'protetor solar fator trinta' else []
    out = search_with_sunscreen_fps_rescue(search, 'protetor solar fps 30', 10)
    assert len(out) == 3 and all((r['sunscreen_fps_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'protetor solar fator trinta' for r in out))
    assert calls[1] == ('protetor solar fator trinta', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_sunscreen_fps_rescue(lambda q, lim: original, 'protetor solar fps 30', 10)
    assert out is original and 'sunscreen_fps_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
