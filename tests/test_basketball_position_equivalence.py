"""Tests basketball position. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_basketball_position_equivalence.py"""
from aurix.basketball_position_equivalence import equivalent_query, search_with_basketball_position_rescue

def test_both_directions():
    assert equivalent_query('basquete posicao 1') == 'basquete posicao armador'
    assert equivalent_query('basquete posicao armador') == 'basquete posicao 1'
    assert equivalent_query('posição pivô') == 'posicao 5'
    assert equivalent_query('BASQUETE POSICAO 2') == 'basquete posicao ala armador'
    assert equivalent_query('quadra ala-pivô') == 'quadra 4'
    assert equivalent_query('posicao ala') == 'posicao 3'

def test_refusals_no_snap():
    for q in ('1', 'armador', 'jogo 1', 'jogo armador', 'basquete posicao 6', 'basquete posicao 0', 'basquete posicao 23', 'basquete posicao cinco', 'basquete posicao centro', 'basquete point guard', 'posicao armadores', 'basquete posicao 1 armador', 'basquete posicao 1 2', 'basquete armador pivo', 'camisa basquete posicao 1', 'futebol posicao 1', 'comprar basquete ala', 'loja basquete posicao 5', 'promocao quadra pivo', 'basquete', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'basquete posicao armador' else []
    out = search_with_basketball_position_rescue(search, 'basquete posicao 1', 10)
    assert len(out) == 3
    assert all((r['basketball_position_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'basquete posicao armador' for r in out))
    assert calls[1] == ('basquete posicao armador', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_basketball_position_rescue(lambda q, lim: original, 'basquete posicao 1', 10)
    assert out is original
    assert 'basketball_position_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
