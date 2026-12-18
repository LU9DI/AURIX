"""Tests CEFR level. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_cefr_level_equivalence.py"""
from aurix.cefr_level_equivalence import equivalent_query, search_with_cefr_level_rescue

def test_both_directions():
    assert equivalent_query('ingles cefr intermediario') == 'ingles cefr b1'
    assert equivalent_query('ingles cefr b1') == 'ingles cefr intermediario'
    assert equivalent_query('cefr proficiência') == 'cefr c2'
    assert equivalent_query('CEFR INICIANTE') == 'cefr a1'
    assert equivalent_query('cefr a2') == 'cefr elementar'
    assert equivalent_query('cefr intermediario avancado') == 'cefr b2'
    assert equivalent_query('cefr b2') == 'cefr intermediario avancado'
    assert equivalent_query('cefr avancado') == 'cefr c1'

def test_refusals_no_snap():
    for q in ('intermediario', 'b1', 'ingles intermediario', 'ingles b1', 'cefr basico', 'cefr fluente', 'cefr nativo', 'cefr a3', 'cefr b0', 'cefr c3', 'cefr d1', 'cefr a', 'cefr 1', 'cefr a 1', 'cefr a-1', 'cefr um', 'cefr intermediario b1', 'cefr iniciante elementar', 'cefr avancado preco', 'matricula cefr b2', 'cefr proficiencia desconto', 'cefr intermediario mensalidade', 'cefr', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'ingles cefr b1' else []
    out = search_with_cefr_level_rescue(search, 'ingles cefr intermediario', 10)
    assert len(out) == 3
    assert all((r['cefr_level_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'ingles cefr b1' for r in out))
    assert calls[1] == ('ingles cefr b1', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_cefr_level_rescue(lambda q, lim: original, 'ingles cefr intermediario', 10)
    assert out is original
    assert 'cefr_level_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
