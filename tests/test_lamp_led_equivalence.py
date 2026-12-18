"""Tests for lamp LED equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_lamp_led_equivalence.py
"""
from aurix.lamp_led_equivalence import equivalent_query, search_with_lamp_led_rescue

def test_both_directions():
    assert equivalent_query('lampada led 9w') == 'lampada incandescente 60w'
    assert equivalent_query('lâmpada LED de 9 watts') == 'lampada incandescente 60w'
    assert equivalent_query('lampada incandescente 60w') == 'lampada led 9w'
    assert equivalent_query('lampadas 100 w incandescente') == 'lampadas 15w led'
    assert equivalent_query('lampada led branca 15w') == 'lampada incandescente branca 100w'
    assert equivalent_query('LAMPADA INCANDESCENTES 40W') == 'lampada led 5w'

def test_refusals_no_snap():
    for query in ('led 9w', 'incandescente 60w', 'lampada led 8w', 'lampada led 10w', 'lampada incandescente 45w', 'lampada incandescente 200w', 'lampada led 60w', 'lampada incandescente 9w', 'lampada led 4,5w', 'lampada led nove watts', 'lampada led 9w 15w', 'lampada led incandescente 9w', '2 lampadas led 9w', 'lampada led 9w 220v', 'lampada led 9w e27', 'lampada led 9w 800lm', 'lampada fluorescente led 9w', 'motor lampada led 9w', 'lampada', ''):
        assert equivalent_query(query) is None, query

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == 'lampada incandescente 60w':
            return [{'id': 'd%d' % i} for i in range(10)]
        return []
    out = search_with_lamp_led_rescue(search, 'lampada led 9w', 10)
    assert len(out) == 3
    assert all((r['lamp_led_equivalence'] is True for r in out))
    assert all((r['transformed_query'] == 'lampada incandescente 60w' for r in out))
    assert calls[0][1] == 10
    assert calls[1] == ('lampada incandescente 60w', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]

    def search(query, limit):
        return original
    out = search_with_lamp_led_rescue(search, 'lampada led 9w', 10)
    assert out is original
    assert 'lamp_led_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for test in tests:
        test()
        print('ok', test.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
