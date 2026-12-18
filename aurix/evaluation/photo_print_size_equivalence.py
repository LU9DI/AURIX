"""Synthetic gate for photo print size equivalence.

Pre-registered in docs/PHOTO_PRINT_SIZE_EQUIVALENCE.md
before first execution. Mechanism only: two synthetic
corpora (inch-form only / cm-form only), a tiny
standalone AND index standing in for the real index,
no holdout reuse, no real corpus.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata

from aurix.photo_print_size_equivalence import (
    CM_TO_INCH,
    search_with_photo_print_size_rescue,
)


def _tokens(text: str) -> set:
    folded = unicodedata.normalize("NFKD", text.lower())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return set(re.findall(r"[0-9]+x[0-9]+[a-z]*|[a-z]+[0-9]+|[a-z]+|[0-9]+",
                          folded))


class AndIndex:
    """Minimal AND index: a doc matches iff it contains
    every query token. Deterministic order by doc id."""

    def __init__(self, docs: dict):
        self.docs = {doc_id: _tokens(text) for doc_id, text in docs.items()}

    def search(self, query: str, limit: int = 10) -> list:
        wanted = _tokens(query)
        if not wanted:
            return []
        hits = [d for d in sorted(self.docs) if wanted <= self.docs[d]]
        return [{"id": d} for d in hits[:limit]]


def _corpus(form: str) -> dict:
    docs = {}
    for cm, inch in sorted(CM_TO_INCH.items()):
        if form == "inch":
            docs["i%s" % cm] = "foto moldura %s revelacao" % inch
        else:
            docs["c%s" % cm] = "foto moldura %s revelacao" % cm
    docs["distractor-1"] = "foto revelacao digital"
    docs["distractor-2"] = "moldura madeira foto"
    docs["distractor-3"] = "album fotos familia"
    return docs


def _recall_at_10(results: list, relevant: str) -> float:
    return 1.0 if relevant in [r["id"] for r in results[:10]] else 0.0


def _sign_p(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(max(wins, losses), n + 1))
    return min(1.0, 2.0 * tail / (2 ** n))


def _direction(index: AndIndex, queries: list) -> dict:
    base = rescue = only_base = wins = losses = 0
    latencies = []
    for query, relevant in queries:
        b = _recall_at_10(index.search(query, 10), relevant)
        t0 = time.perf_counter()
        r = _recall_at_10(
            search_with_photo_print_size_rescue(index.search, query, 10),
            relevant,
        )
        latencies.append((time.perf_counter() - t0) * 1000.0)
        base += b
        rescue += r
        if b and not r:
            only_base += 1
            losses += 1
        if r and not b:
            wins += 1
    latencies.sort()
    p95 = latencies[min(len(latencies) - 1, math.ceil(0.95 * len(latencies)) - 1)]
    return {
        "n": len(queries),
        "baseline_recall@10": base / len(queries),
        "rescue_recall@10": rescue / len(queries),
        "only_baseline": only_base,
        "sign_p": _sign_p(wins, losses),
        "p95_ms": p95,
    }


def run_gate() -> dict:
    inch_index = AndIndex(_corpus("inch"))  # foto 4x6 ...
    cm_index = AndIndex(_corpus("cm"))      # foto 10x15 ...

    cm_queries = []
    for cm in sorted(CM_TO_INCH):
        cm_queries.append(("foto %s" % cm, "i%s" % cm))
        a, b = cm.split("x")
        cm_queries.append(("foto %s x %s cm" % (a, b), "i%s" % cm))
        cm_queries.append(("moldura %scm" % cm, "i%s" % cm))
    inch_queries = []
    for cm, inch in sorted(CM_TO_INCH.items()):
        inch_queries.append(("foto %s" % inch, "c%s" % cm))
        a, b = inch.split("x")
        inch_queries.append(("foto %s x %s polegadas" % (a, b),
                             "c%s" % cm))
        inch_queries.append(("moldura %spol" % inch, "c%s" % cm))

    cm_dir = _direction(inch_index, cm_queries)
    inch_dir = _direction(cm_index, inch_queries)

    correct = [("foto 4x6", inch_index),
               ("foto 10x15", cm_index),
               ("moldura 8x10", inch_index),
               ("foto 20x25 revelacao", cm_index)]
    nonsense = [("foto 99x99", inch_index),
                ("xyz abc", inch_index),
                ("foto", inch_index), ("", cm_index)]
    guard = [
        ("10x15", inch_index), ("4x6", cm_index),
        ("foto 9x12", inch_index), ("foto 15x10", inch_index),
        ("foto 10x15 polegadas", inch_index),
        ("foto 4x6 cm", cm_index),
        ("foto 10x15 20 unidades", inch_index),
        ("foto 10x15 13x18", inch_index),
        ("tela foto 20x30", cm_index),
        ("foto a4 10x15", inch_index),
        ("moldura janela 20x30", cm_index),
        ("foto 10,5x15", inch_index),
        ("foto dez por quinze", inch_index),
        ("foto 3x5", cm_index),
    ]

    def identical(cases) -> tuple:
        ok = 0
        for query, index in cases:
            before = index.search(query, 10)
            after = search_with_photo_print_size_rescue(index.search, query, 10)
            ok += 1 if before == after else 0
        return ok, len(cases)

    controls = {
        "correct": identical(correct),
        "nonsense": identical(nonsense),
        "guard": identical(guard),
    }
    passed = (
        cm_dir["rescue_recall@10"] >= 0.95
        and inch_dir["rescue_recall@10"] >= 0.95
        and cm_dir["rescue_recall@10"] > cm_dir["baseline_recall@10"]
        and inch_dir["rescue_recall@10"] > inch_dir["baseline_recall@10"]
        and cm_dir["only_baseline"] == 0
        and inch_dir["only_baseline"] == 0
        and all(ok == total for ok, total in controls.values())
        and cm_dir["p95_ms"] < 5.0
        and inch_dir["p95_ms"] < 5.0
    )
    return {
        "cm_to_inch": cm_dir,
        "inch_to_cm": inch_dir,
        "controls": controls,
        "passed": passed,
    }


if __name__ == "__main__":
    result = run_gate()
    for name in ("cm_to_inch", "inch_to_cm"):
        d = result[name]
        print(
            "%s n=%d baseline=%.3f rescue=%.3f only_baseline=%d "
            "sign_p=%.3g p95_ms=%.3f"
            % (name, d["n"], d["baseline_recall@10"],
               d["rescue_recall@10"], d["only_baseline"],
               d["sign_p"], d["p95_ms"])
        )
    for name, (ok, total) in result["controls"].items():
        print("control %s %d/%d identical" % (name, ok, total))
    print("GATE", "PASS" if result["passed"] else "FAIL")
