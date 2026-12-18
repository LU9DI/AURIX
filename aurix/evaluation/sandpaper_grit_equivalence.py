"""Synthetic gate for sandpaper grit equivalence.

Pre-registered in docs/SANDPAPER_GRIT_EQUIVALENCE.md
before first execution. Mechanism only: two synthetic
corpora (P-form only / bare-form only), a tiny standalone
AND index standing in for the real index, no holdout
reuse, no real corpus.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata

from aurix.sandpaper_grit_equivalence import (
    GRITS,
    search_with_sandpaper_grit_rescue,
)


def _tokens(text: str) -> set:
    folded = unicodedata.normalize("NFKD", text.lower())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return set(re.findall(r"[a-z]+[0-9]+|[a-z]+|[0-9]+", folded))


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
    for g in sorted(GRITS):
        if form == "p":
            docs["p%d" % g] = "lixa p%d folha abrasiva" % g
        else:
            docs["b%d" % g] = "lixa grao %d folha abrasiva" % g
    docs["distractor-1"] = "lixa folha abrasiva para madeira"
    docs["distractor-2"] = "papel abrasivo folha"
    docs["distractor-3"] = "lixamento madeira acabamento"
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
            search_with_sandpaper_grit_rescue(index.search, query, 10),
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
    p_index = AndIndex(_corpus("p"))      # docs: lixa p120 ...
    bare_index = AndIndex(_corpus("bare"))  # docs: lixa grao 120 ...

    bare_queries = []
    for g in sorted(GRITS):
        bare_queries.append(("lixa grao %d" % g, "p%d" % g))
        bare_queries.append(("lixa %d" % g, "p%d" % g))
    p_queries = []
    for g in sorted(GRITS):
        p_queries.append(("lixa p%d" % g, "b%d" % g))
        p_queries.append(("lixa p %d" % g, "b%d" % g))

    bare_dir = _direction(p_index, bare_queries)
    p_dir = _direction(bare_index, p_queries)

    correct = [("lixa p120", p_index), ("lixa grao 120", bare_index),
               ("lixa p40 folha", p_index), ("lixa 320 folha", bare_index)]
    nonsense = [("lixa grao 999", p_index), ("xyz abc", p_index),
                ("lixa", p_index), ("", bare_index)]
    guard = [
        ("lixa ansi 120", p_index), ("lixa cami 120", p_index),
        ("lixa jis 120", p_index), ("lixa 120 micras", p_index),
        ("lixa de unha 120", p_index), ("lapis grafite 120", p_index),
        ("120", p_index), ("p120", bare_index),
        ("lixa 121", p_index), ("lixa 90", p_index),
        ("lixa p120 p220", bare_index),
        ("lixa 120 230x280", p_index),
        ("lixa grao cento e vinte", p_index),
    ]

    def identical(cases) -> tuple:
        ok = 0
        for query, index in cases:
            before = index.search(query, 10)
            after = search_with_sandpaper_grit_rescue(index.search, query, 10)
            ok += 1 if before == after else 0
        return ok, len(cases)

    controls = {
        "correct": identical(correct),
        "nonsense": identical(nonsense),
        "guard": identical(guard),
    }
    passed = (
        bare_dir["rescue_recall@10"] >= 0.95
        and p_dir["rescue_recall@10"] >= 0.95
        and bare_dir["rescue_recall@10"] > bare_dir["baseline_recall@10"]
        and p_dir["rescue_recall@10"] > p_dir["baseline_recall@10"]
        and bare_dir["only_baseline"] == 0
        and p_dir["only_baseline"] == 0
        and all(ok == total for ok, total in controls.values())
        and bare_dir["p95_ms"] < 5.0
        and p_dir["p95_ms"] < 5.0
    )
    return {
        "bare_to_p": bare_dir,
        "p_to_bare": p_dir,
        "controls": controls,
        "passed": passed,
    }


if __name__ == "__main__":
    result = run_gate()
    for name in ("bare_to_p", "p_to_bare"):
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
