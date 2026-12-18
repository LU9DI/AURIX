"""Tests crochet hook size. pytest absent in VM
(declared); manual harness:
PYTHONPATH=. python3 tests/test_crochet_hook_size_equivalence.py"""
from aurix.crochet_hook_size_equivalence import equivalent_query, search_with_crochet_hook_size_rescue

def test_both_directions():
    assert equivalent_query('agulha croche 4mm') == 'agulha croche quatro mm'
    assert equivalent_query('agulha croche quatro mm') == 'agulha croche 4mm'
    assert equivalent_query('croche 6mm') == 'croche seis mm'
    assert equivalent_query('agulhas oito mm') == 'agulhas 8mm'
    assert equivalent_query('2mm agulha') == 'dois mm agulha'
    assert equivalent_query('AGULHA CROCHE 5MM') == 'agulha croche cinco mm'
    assert equivalent_query('agulha crochê três mm') == 'agulha croche 3mm'
    assert equivalent_query('croche sete mm') == 'croche 7mm'

def test_refusals_no_snap():
    for q in ('4mm', 'quatro mm', 'agulha croche 1mm', 'agulha croche 9mm', 'agulha croche 10mm', 'agulha croche 3.5mm', 'agulha croche tres virgula cinco mm', 'agulha croche 4 mm', 'agulha croche mm', 'agulha croche 4mm 5mm', 'agulha croche 4mm cinco mm', 'seringa agulha croche 4mm', 'tatuagem agulha quatro mm', 'agulha croche 4mm preco', 'telefone croche quatro mm', 'duas agulhas croche 4mm', 'agulha croche quatro', 'croche quatro mm cinco mm', 'agulha croche', ''):
        assert equivalent_query(q) is None, q

def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(q, limit):
        calls.append((q, limit))
        return [{'id': 'd%d' % i} for i in range(10)] if q == 'agulha croche quatro mm' else []
    out = search_with_crochet_hook_size_rescue(search, 'agulha croche 4mm', 10)
    assert len(out) == 3
    assert all((r['crochet_hook_size_equivalence'] for r in out))
    assert all((r['transformed_query'] == 'agulha croche quatro mm' for r in out))
    assert calls[1] == ('agulha croche quatro mm', 3)

def test_nonempty_and_untouched():
    original = [{'id': 'x'}]
    out = search_with_crochet_hook_size_rescue(lambda q, lim: original, 'agulha croche 4mm', 10)
    assert out is original
    assert 'crochet_hook_size_equivalence' not in out[0]
if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print('%d/%d tests passed (manual harness, pytest absent)' % (len(tests), len(tests)))
