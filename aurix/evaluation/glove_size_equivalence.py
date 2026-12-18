"""Synthetic gate for glove size equivalence.

Pre-registered in docs/GLOVE_SIZE_EQUIVALENCE.md
before first execution. Mechanism only: two synthetic
corpora (letter-form only / number-form only), a tiny
standalone AND index standing in for the real index,
no holdout reuse, no real corpus.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata

from aurix.glove_size_equivalence import (
    NUMBER_TO_LETTER,
    search_with_glove_size_rescue,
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
    for number, letter in sorted(NUMBER_TO_LETTER.items()):
        if form == "letter":
            docs["l%d" % number] = "luva tamanho %s vaqueta" % letter
        else:
            docs["n%d" % number] = "luva tamanho %d vaqueta" % number
    docs["distractor-1"] = "luva vaqueta couro trabalho"
    docs["distractor-2"] = "par de luvas raspa"
    docs["distractor-3"] = "luva couro soldador"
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
            search_with_glove_size_rescue(index.search, query, 10),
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
    letter_index = AndIndex(_corpus("letter"))  # luva tamanho g ...
    number_index = AndIndex(_corpus("number"))  # luva tamanho 9 ...

    number_queries = []
    for number in sorted(NUMBER_TO_LETTER):
        number_queries.append(("luva tamanho %d" % number, "l%d" % number))
        number_queries.append(("luva %d" % number, "l%d" % number))
        number_queries.append(("luva tam %d vaqueta" % number,
                               "l%d" % number))
    letter_queries = []
    for number, letter in sorted(NUMBER_TO_LETTER.items()):
        letter_queries.append(("luva tamanho %s" % letter, "n%d" % number))
        letter_queries.append(("luva %s" % letter, "n%d" % number))
        letter_queries.append(("luva tam %s vaqueta" % letter,
                               "n%d" % number))

    number_dir = _direction(letter_index, number_queries)
    letter_dir = _direction(number_index, letter_queries)

    correct = [("luva tamanho g", letter_index),
               ("luva 9", number_index),
               ("luva gg vaqueta", letter_index),
               ("luva 7 vaqueta", number_index)]
    nonsense = [("luva tamanho 99", letter_index),
                ("xyz abc", letter_index),
                ("luva", letter_index), ("", number_index)]
    guard = [
        ("luva pvc g", number_index), ("luva boxe 9", letter_index),
        ("luva latex g", number_index),
        ("luva procedimento m", number_index),
        ("luva goleiro 9", letter_index),
        ("luva forno g", number_index),
        ("tamanho g", number_index), ("9", letter_index),
        ("luva 12", letter_index), ("luva 5", letter_index),
        ("luva g gg", number_index),
        ("luva 9 25mm", letter_index),
        ("luva tamanho nove", letter_index),
        ("luva egg", number_index),
    ]

    def identical(cases) -> tuple:
        ok = 0
        for query, index in cases:
            before = index.search(query, 10)
            after = search_with_glove_size_rescue(index.search, query, 10)
            ok += 1 if before == after else 0
        return ok, len(cases)

    controls = {
        "correct": identical(correct),
        "nonsense": identical(nonsense),
        "guard": identical(guard),
    }
    passed = (
        number_dir["rescue_recall@10"] >= 0.95
        and letter_dir["rescue_recall@10"] >= 0.95
        and number_dir["rescue_recall@10"] > number_dir["baseline_recall@10"]
        and letter_dir["rescue_recall@10"] > letter_dir["baseline_recall@10"]
        and number_dir["only_baseline"] == 0
        and letter_dir["only_baseline"] == 0
        and all(ok == total for ok, total in controls.values())
        and number_dir["p95_ms"] < 5.0
        and letter_dir["p95_ms"] < 5.0
    )
    return {
        "number_to_letter": number_dir,
        "letter_to_number": letter_dir,
        "controls": controls,
        "passed": passed,
    }


if __name__ == "__main__":
    result = run_gate()
    for name in ("number_to_letter", "letter_to_number"):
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
