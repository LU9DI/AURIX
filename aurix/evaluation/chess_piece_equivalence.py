"""Synthetic gate for chess piece equivalence.

Pre-registered in docs/CHESS_PIECE_EQUIVALENCE.md
before first execution. Mechanism only: two synthetic
corpora (PT-form only / EN-form only), a tiny standalone
AND index standing in for the real index, no holdout
reuse, no real corpus.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata

from aurix.chess_piece_equivalence import (
    PT_TO_EN,
    search_with_chess_piece_rescue,
)


def _tokens(text: str) -> set:
    folded = unicodedata.normalize("NFKD", text.lower())
    folded = "".join(c for c in folded
                     if not unicodedata.combining(c))
    return set(re.findall(r"[a-z]+|[0-9]+", folded))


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
    for i, (pt, en) in enumerate(PT_TO_EN.items()):
        phrase = pt if form == "pt" else en
        docs["d%d" % i] = "xadrez %s tabuleiro" % phrase
    docs["distractor-1"] = "xadrez tabuleiro regras"
    docs["distractor-2"] = "cavalo fazenda animal"
    docs["distractor-3"] = "salada tomate cebola"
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
            search_with_chess_piece_rescue(
                index.search, query, 10),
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
    pt_index = AndIndex(_corpus("pt"))
    en_index = AndIndex(_corpus("en"))

    # PT queries against EN-only corpus, 3 phrasings/pair.
    pt_queries = []
    for i, pt in enumerate(PT_TO_EN):
        pt_queries.append(("xadrez %s" % pt, "d%d" % i))
        pt_queries.append(
            ("xadrez %s tabuleiro" % pt, "d%d" % i))
        pt_queries.append(("tabuleiro xadrez %s" % pt,
                           "d%d" % i))
    # EN queries against PT-only corpus, 3 phrasings/pair.
    en_queries = []
    for i, en in enumerate(PT_TO_EN.values()):
        en_queries.append(("xadrez %s" % en, "d%d" % i))
        en_queries.append(
            ("xadrez %s tabuleiro" % en, "d%d" % i))
        en_queries.append(("tabuleiro xadrez %s" % en,
                           "d%d" % i))

    pt_dir = _direction(en_index, pt_queries)
    en_dir = _direction(pt_index, en_queries)

    correct = [("xadrez rei", pt_index),
               ("xadrez king", en_index),
               ("xadrez cavalo tabuleiro", pt_index),
               ("xadrez pawn tabuleiro", en_index)]
    nonsense = [("xadrez xyz", en_index),
                ("xyz abc", pt_index),
                ("xadrez", en_index), ("", pt_index)]
    guard = [
        ("rei", en_index), ("king", pt_index),
        ("xadrez castle", en_index),
        ("xadrez elefante", en_index),
        ("xadrez damas", en_index),
        ("xadrez rei rainha", en_index),
        ("xadrez rei king", pt_index),
        ("xadrez peao e4", en_index),
        ("rei carnaval xadrez", en_index),
        ("rainha abelha xadrez", en_index),
        ("torre predio xadrez", en_index),
        ("bispo igreja xadrez", en_index),
        ("cavalo fazenda xadrez", en_index),
        ("peao obra xadrez", en_index),
    ]

    def identical(cases) -> tuple:
        ok = 0
        for query, index in cases:
            before = index.search(query, 10)
            after = search_with_chess_piece_rescue(
                index.search, query, 10)
            ok += 1 if before == after else 0
        return ok, len(cases)

    controls = {
        "correct": identical(correct),
        "nonsense": identical(nonsense),
        "guard": identical(guard),
    }
    passed = (
        pt_dir["rescue_recall@10"] >= 0.95
        and en_dir["rescue_recall@10"] >= 0.95
        and pt_dir["rescue_recall@10"]
        > pt_dir["baseline_recall@10"]
        and en_dir["rescue_recall@10"]
        > en_dir["baseline_recall@10"]
        and pt_dir["only_baseline"] == 0
        and en_dir["only_baseline"] == 0
        and all(ok == total for ok, total in controls.values())
        and pt_dir["p95_ms"] < 5.0
        and en_dir["p95_ms"] < 5.0
    )
    return {
        "pt_to_en": pt_dir,
        "en_to_pt": en_dir,
        "controls": controls,
        "passed": passed,
    }


if __name__ == "__main__":
    result = run_gate()
    for name in ("pt_to_en", "en_to_pt"):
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
