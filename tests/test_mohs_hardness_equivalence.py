"""Tests Mohs hardness. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_mohs_hardness_equivalence.py"""
from aurix.mohs_hardness_equivalence import equivalent_query, search_with_mohs_hardness_rescue

def test_both_directions():
    assert equivalent_query('dureza mohs quartzo') == 'dureza mohs 7'
    assert equivalent_query('dureza mohs 7') == 'dureza mohs quartzo'
    assert equivalent_query('escala mohs topázio') == 'escala mohs 8'
    assert equivalent_query('MOHS ORTOCLÁSIO') == 'mohs 6'
    assert equivalent_query('mohs 10') == 'mohs diamante'
    assert equivalent_query('mohs 1') == 'mohs talco'

def test_refusals_no_snap():
    for q in ('quartzo', '7', 'dureza quartzo', 'dureza 7', 'mohs ametista', 'mohs esmeralda', 'mohs gesso', 'mohs feldspato', 'mohs safira', 'mohs 0', 'mohs 11', 'mohs 7,5', 'mohs 7.5', 'mohs sete', 'mohs quartzo 7', 'mohs quartzo topazio', 'mohs diamante preco', 'anel mohs diamante', 'mohs talco cosmetico', 'relogio mohs quartzo', 'mohs', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'dureza mohs 7' else []
    out = search_with_mohs_hardness_rescue(search, 'dureza mohs quartzo', 10)
    assert len(out) == 3
    assert all((r['mohs_hardness_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'dureza mohs 7' for r in out))
    assert calls[1] == ('dureza mohs 7', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_mohs_hardness_rescue(lambda q, lim: original, 'dureza mohs quartzo', 10)
    assert out is original
    assert 'mohs_hardness_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
