"""Synthetic gate for lamp LED equivalence.

Pre-registered in docs/LAMP_LED_EQUIVALENCE.md before
first execution. Mechanism only: two synthetic corpora
(incandescent-form only / LED-form only), a tiny
standalone AND index standing in for the real index,
no holdout reuse, no real corpus.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata

from aurix.lamp_led_equivalence import (
    LED_TO_INCANDESCENT,
    search_with_lamp_led_rescue,
)


def _tokens(text: str) -> set:
    folded = unicodedata.normalize("NFKD", text.lower())
    folded = "".join(c for c in folded
                     if not unicodedata.combining(c))
    return set(re.findall(
        r"[a-z]+[0-9]+|[0-9]+[a-z]+|[a-z]+|[0-9]+", folded))


class AndIndex:
    """Minimal AND index: a doc matches iff it contains
    every query token. Deterministic order by doc id."""

    def __init__(self, docs: dict):
        self.docs = {d: _tokens(t) for d, t in docs.items()}

    def search(self, query: str, limit: int = 10) -> list:
        wanted = _tokens(query)
        if not wanted:
            return []
        hits = [d for d in sorted(self.docs)
                if wanted <= self.docs[d]]
        return [{"id": d} for d in hits[:limit]]


def _corpus(form: str) -> dict:
    docs = {}
    for led, inc in sorted(LED_TO_INCANDESCENT.items()):
        if form == "incandescent":
            docs["i%d" % led] = \
                "lampada incandescente %dw rosca" % inc
        else:
            docs["l%d" % led] = "lampada led %dw rosca" % led
    docs["distractor-1"] = "lampada decorativa teto"
    docs["distractor-2"] = "luminaria mesa leitura"
    docs["distractor-3"] = "abajur quarto lampada"
    return docs


def _recall_at_10(results: list, relevant: str) -> float:
    return 1.0 if relevant in [r["id"]
                               for r in results[:10]] else 0.0


def _sign_p(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k)
               for k in range(max(wins, losses), n + 1))
    return min(1.0, 2.0 * tail / (2 ** n))


def _direction(index: AndIndex, queries: list) -> dict:
    base = rescue = only_base = wins = losses = 0
    latencies = []
    for query, relevant in queries:
        b = _recall_at_10(index.search(query, 10), relevant)
        t0 = time.perf_counter()
        r = _recall_at_10(
            search_with_lamp_led_rescue(index.search, query, 10),
            relevant)
        latencies.append((time.perf_counter() - t0) * 1000.0)
        base += b
        rescue += r
        if b and not r:
            only_base += 1
            losses += 1
        if r and not b:
            wins += 1
    latencies.sort()
    p95 = latencies[min(len(latencies) - 1,
                        math.ceil(0.95 * len(latencies)) - 1)]
    return {
        "n": len(queries),
        "baseline_recall@10": base / len(queries),
        "rescue_recall@10": rescue / len(queries),
        "only_baseline": only_base,
        "sign_p": _sign_p(wins, losses),
        "p95_ms": p95,
    }


def run_gate() -> dict:
    inc_index = AndIndex(_corpus("incandescent"))
    led_index = AndIndex(_corpus("led"))

    led_queries = []
    for led in sorted(LED_TO_INCANDESCENT):
        led_queries.append(("lampada led %dw" % led, "i%d" % led))
        led_queries.append(
            ("lampada led de %d watts" % led, "i%d" % led))
        led_queries.append(
            ("lampada %d w led" % led, "i%d" % led))
    inc_queries = []
    for led, inc in sorted(LED_TO_INCANDESCENT.items()):
        inc_queries.append(
            ("lampada incandescente %dw" % inc, "l%d" % led))
        inc_queries.append(
            ("lampada incandescente de %d watts" % inc,
             "l%d" % led))
        inc_queries.append(
            ("lampada %d w incandescente" % inc, "l%d" % led))

    led_dir = _direction(inc_index, led_queries)
    inc_dir = _direction(led_index, inc_queries)

    correct = [("lampada led 9w", led_index),
               ("lampada incandescente 60w", inc_index),
               ("lampada led 15w rosca", led_index),
               ("lampada incandescente 100w rosca", inc_index)]
    nonsense = [("lampada led 99w", inc_index),
                ("xyz abc", inc_index),
                ("lampada", led_index), ("", led_index)]
    guard = [
        ("led 9w", inc_index), ("incandescente 60w", led_index),
        ("lampada led 8w", inc_index),
        ("lampada led 10w", inc_index),
        ("lampada incandescente 45w", led_index),
        ("lampada led 60w", inc_index),
        ("lampada incandescente 9w", led_index),
        ("lampada led 9w 220v", inc_index),
        ("lampada led 9w e27", inc_index),
        ("2 lampadas led 9w", inc_index),
        ("lampada led 9w 15w", inc_index),
        ("lampada fluorescente led 9w", inc_index),
        ("lampada led 4,5w", inc_index),
        ("lampada led nove watts", inc_index),
    ]

    def identical(cases) -> tuple:
        ok = 0
        for query, index in cases:
            before = index.search(query, 10)
            after = search_with_lamp_led_rescue(
                index.search, query, 10)
            ok += 1 if before == after else 0
        return ok, len(cases)

    controls = {
        "correct": identical(correct),
        "nonsense": identical(nonsense),
        "guard": identical(guard),
    }
    passed = (
        led_dir["rescue_recall@10"] >= 0.95
        and inc_dir["rescue_recall@10"] >= 0.95
        and led_dir["rescue_recall@10"]
        > led_dir["baseline_recall@10"]
        and inc_dir["rescue_recall@10"]
        > inc_dir["baseline_recall@10"]
        and led_dir["only_baseline"] == 0
        and inc_dir["only_baseline"] == 0
        and all(ok == total for ok, total in controls.values())
        and led_dir["p95_ms"] < 5.0
        and inc_dir["p95_ms"] < 5.0
    )
    return {
        "led_to_incandescent": led_dir,
        "incandescent_to_led": inc_dir,
        "controls": controls,
        "passed": passed,
    }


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
