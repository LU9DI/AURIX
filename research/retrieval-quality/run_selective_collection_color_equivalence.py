"""Run the pre-registered synthetic gate (night94)."""
from aurix.evaluation.selective_collection_color_equivalence import run_gate
if __name__ == '__main__':
    r = run_gate()
    for n in ('color_to_material', 'material_to_color'):
        d = r[n]
        print('%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d sign_p=%.3g p95_ms=%.3f' % (n, d['n'], d['baseline_recall@10'], d['rescue_recall@10'], d['only_baseline'], d['sign_p'], d['p95_ms']))
    for n, (o, t) in r['controls'].items():
        print('control %s %d/%d identical' % (n, o, t))
    print('GATE', 'PASS' if r['passed'] else 'FAIL')
