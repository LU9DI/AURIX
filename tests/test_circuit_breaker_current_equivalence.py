"""Tests circuit breaker current. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_circuit_breaker_current_equivalence.py"""
from aurix.circuit_breaker_current_equivalence import equivalent_query, search_with_circuit_breaker_current_rescue

def test_both_directions():
    assert equivalent_query('disjuntor 20a') == 'disjuntor vinte amperes'
    assert equivalent_query('disjuntor vinte amperes') == 'disjuntor 20a'
    assert equivalent_query('disjuntor bipolar 32a') == 'disjuntor bipolar trinta e dois amperes'
    assert equivalent_query('disjuntores sessenta e três amperes') == 'disjuntores 63a'
    assert equivalent_query('25a disjuntor') == 'vinte e cinco amperes disjuntor'
    assert equivalent_query('DISJUNTOR DIN 16A') == 'disjuntor din dezesseis amperes'
    assert equivalent_query('unipolar dez amperes') == 'unipolar 10a'
    assert equivalent_query('tripolar 50a') == 'tripolar cinquenta amperes'

def test_refusals_no_snap():
    for q in ('20a', 'vinte amperes', 'disjuntor 6a', 'disjuntor 15a', 'disjuntor 100a', 'disjuntor quinze amperes', 'disjuntor trinta amperes', 'disjuntor 20 a', 'disjuntor 20', 'disjuntor amperes', 'disjuntor a', 'disjuntor 20a 32a', 'disjuntor 20a trinta e dois amperes', 'disjuntor 20a preco', 'telefone disjuntor vinte amperes', 'dois disjuntores 20a', 'disjuntor vinte', 'tomada disjuntor vinte amperes', 'disjuntor bipolar', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'disjuntor vinte amperes' else []
    out = search_with_circuit_breaker_current_rescue(search, 'disjuntor 20a', 10)
    assert len(out) == 3
    assert all((r['circuit_breaker_current_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'disjuntor vinte amperes' for r in out))
    assert calls[1] == ('disjuntor vinte amperes', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_circuit_breaker_current_rescue(lambda q, lim: original, 'disjuntor 20a', 10)
    assert out is original
    assert 'circuit_breaker_current_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
