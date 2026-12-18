"""Tests NATO phonetic. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_nato_phonetic_equivalence.py"""
from aurix.nato_phonetic_equivalence import equivalent_query, search_with_nato_phonetic_rescue

def test_both_directions():
    assert equivalent_query('alfabeto fonetico alfa') == 'alfabeto fonetico a'
    assert equivalent_query('alfabeto fonetico a') == 'alfabeto fonetico alfa'
    assert equivalent_query('fonetico índia') == 'fonetico i'
    assert equivalent_query('NATO ZULU') == 'nato z'
    assert equivalent_query('nato x') == 'nato xray'
    assert equivalent_query('fonetico juliett') == 'fonetico j'
    assert equivalent_query('fonetico w') == 'fonetico whiskey'

def test_refusals_no_snap():
    for q in ('alfa', 'a', 'alfabeto alfa', 'alfabeto a', 'fonetico alpha', 'fonetico juliet', 'fonetico whisky', 'fonetico eco', 'fonetico x ray', 'fonetico xis', 'fonetico uniforme', 'fonetico 1', 'fonetico um', 'fonetico alfa bravo', 'fonetico alfa a', 'fonetico hotel reserva', 'preco fonetico b', 'fonetico tango desconto', 'viagem fonetico india', 'fonetico oscar premio', 'fonetico', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'alfabeto fonetico a' else []
    out = search_with_nato_phonetic_rescue(search, 'alfabeto fonetico alfa', 10)
    assert len(out) == 3
    assert all((r['nato_phonetic_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'alfabeto fonetico a' for r in out))
    assert calls[1] == ('alfabeto fonetico a', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_nato_phonetic_rescue(lambda q, lim: original, 'alfabeto fonetico alfa', 10)
    assert out is original
    assert 'nato_phonetic_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
