"""Tests blood type. pytest absent in VM (declared);
manual harness: PYTHONPATH=. python3 tests/test_blood_type_equivalence.py"""
from aurix.blood_type_equivalence import equivalent_query, search_with_blood_type_rescue

def test_both_directions():
    assert equivalent_query('sangue o positivo') == 'sangue o+'
    assert equivalent_query('sangue o+') == 'sangue o positivo'
    assert equivalent_query('tipo ab negativo sangue') == 'tipo ab- sangue'
    assert equivalent_query('tipo ab- sangue') == 'tipo ab negativo sangue'
    assert equivalent_query('doacao sangue a positivo') == 'doacao sangue a+'
    assert equivalent_query('hemocentro b-') == 'hemocentro b negativo'
    assert equivalent_query('SANGUE O POSITIVO') == 'sangue o+'
    assert equivalent_query('doação sangue o positivo') == 'doacao sangue o+'

def test_refusals_no_snap():
    for q in ('o positivo', 'o+', 'sangue c positivo', 'sangue a pos', 'sangue a neg', 'sangue a neutro', 'sangue rh positivo', 'sangue o positivo negativo', 'sangue o+ positivo', 'sangue o+ a+', 'sangue o positivo a negativo', 'sangue o positivo 2026', 'nota a+ escola', 'sangue a+ nota', 'sangue o positivo gravidez', 'sangue o+ bateria', 'sangue ab positivo saldo', 'sangue o- prova', 'sangue tipo o++', 'sangue', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'sangue o+' else []
    out = search_with_blood_type_rescue(search, 'sangue o positivo', 10)
    assert len(out) == 3 and all((r['blood_type_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'sangue o+' for r in out))
    assert calls[1] == ('sangue o+', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_blood_type_rescue(lambda q, lim: original, 'sangue o positivo', 10)
    assert out is original and 'blood_type_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
