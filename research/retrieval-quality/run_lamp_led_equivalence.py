"""Run the pre-registered synthetic gate (night65)."""

from aurix.evaluation.lamp_led_equivalence import run_gate

if __name__ == "__main__":
    result = run_gate()
    for name in ("led_to_incandescent", "incandescent_to_led"):
        d = result[name]
        print(
            "%s n=%d baseline=%.3f rescue=%.3f "
            "only_baseline=%d sign_p=%.3g p95_ms=%.3f"
            % (name, d["n"], d["baseline_recall@10"],
               d["rescue_recall@10"], d["only_baseline"],
               d["sign_p"], d["p95_ms"]))
    for name, (ok, total) in result["controls"].items():
        print("control %s %d/%d identical" % (name, ok, total))
    print("GATE", "PASS" if result["passed"] else "FAIL")
