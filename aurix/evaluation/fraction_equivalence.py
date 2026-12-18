"""Pre-registered synthetic fraction-equivalence fixture.

NEW synthetic data, generated deterministically here; the
spent NFCorpus/FiQA/ArguAna/SQuAD sets are not touched.
Gate frozen BEFORE first execution
(docs/FRACTION_EQUIVALENCE.md): word_query/symbol_query/
decimal_query target Recall@10 delta >= +0.50 vs relaxed
baseline, one-sided paired sign test p < 0.01 per arm, no
baseline-only case, correct/nonsense/guard identical,
rescue p95 < 80 ms/query.  Synthetic evidence only
measures the mechanism; promotion needs a real consenting
corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.fraction_equivalence import search_fraction_equivalence

# (numerator, denominator, PT-BR word form), hardcoded so
# the fixture does not borrow the module's own table.
_FRACTIONS = (
    (1, 2, "metade"), (1, 3, "um terço"), (2, 3, "dois terços"),
    (1, 4, "um quarto"), (3, 4, "três quartos"),
    (1, 5, "um quinto"), (2, 5, "dois quintos"),
    (3, 5, "três quintos"), (4, 5, "quatro quintos"),
    (1, 6, "um sexto"), (5, 6, "cinco sextos"),
    (1, 7, "um sétimo"), (2, 7, "dois sétimos"),
    (3, 7, "três sétimos"), (1, 8, "um oitavo"),
    (3, 8, "três oitavos"), (5, 8, "cinco oitavos"),
    (7, 8, "sete oitavos"), (1, 9, "um nono"),
    (2, 9, "dois nonos"),
)
# (numerator, denominator, exact decimal literal)
_DECIMALS = (
    (1, 2, "0,5"), (1, 4, "0,25"), (3, 4, "0,75"),
    (1, 5, "0,2"), (2, 5, "0,4"), (3, 5, "0,6"),
    (4, 5, "0,8"), (1, 10, "0,1"), (3, 10, "0,3"),
    (7, 10, "0,7"),
)


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for ctx in ("desconto", "juros", "taxa", "multa"):
        for i in range(30):
            index.register("syn", f"repeater-{ctx}-{i}",
                           title=f"{ctx} {ctx} {ctx}",
                           body=f"{ctx} contexto geral")
    arms: dict[str, list] = {"word_query": [],
                             "symbol_query": [],
                             "decimal_query": [],
                             "correct": []}
    for i, (n, d, word) in enumerate(_FRACTIONS):
        index.register("syn", f"word-{i}",
                       title=f"{n}/{d} desconto",
                       body=f"desconto registro detalhe{i}")
        arms["word_query"].append(
            (f"{word} desconto", f"word-{i}"))
        arms["correct"].append(
            (f"{n}/{d} desconto", f"word-{i}"))
        index.register("syn", f"symbol-{i}",
                       title=f"{word} juros",
                       body=f"juros registro detalhe{i}")
        arms["symbol_query"].append(
            (f"{n}/{d} juros", f"symbol-{i}"))
    for ctx in ("taxa", "multa"):
        for i, (n, d, decimal) in enumerate(_DECIMALS):
            index.register("syn", f"decimal-{ctx}-{i}",
                           title=f"{n}/{d} {ctx}",
                           body=f"{ctx} registro detalhe{i}")
            arms["decimal_query"].append(
                (f"{decimal} {ctx}", f"decimal-{ctx}-{i}"))
    # Reduced values absent from the corpus (unreduced
    # spellings of present values would legitimately rescue).
    arms["nonsense"] = [
        (f"{n}/{d} {ctx}", None)
        for ctx in ("desconto", "juros")
        for n, d in ((4, 7), (5, 7), (6, 7), (4, 9), (5, 9),
                     (7, 9), (8, 9), (1, 10), (3, 10),
                     (9, 10))]
    arms["guard"] = [(q, None) for q in (
        "3/2 desconto", "0/2 desconto", "1/0 desconto",
        "1/11 desconto", "01/2 desconto", "50% desconto",
        "0,33 desconto", "2,5 desconto", "meio desconto",
        "um meio desconto", "quarto desconto",
        "terço desconto")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_fraction_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("fraction_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["fraction_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("word_query", "symbol_query", "decimal_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_fraction_equivalence(index, query,
                                               limit=10)
            latencies_ms.append(
                (time.perf_counter() - start) * 1000)
            b = target in {h["id"] for h in base}
            m = target in {h["id"] for h in hits}
            base_ok += b
            rescue_ok += m
            only_rescue += m and not b
            only_base += b and not m
        n = len(arms[arm])
        out[f"n_{arm}"] = n
        out[f"baseline_{arm}_recall_at_10"] = base_ok / n
        out[f"rescue_{arm}_recall_at_10"] = rescue_ok / n
        out[f"{arm}_delta"] = (rescue_ok - base_ok) / n
        out[f"{arm}_only_rescue"] = only_rescue
        out[f"{arm}_only_baseline"] = only_base
        out[f"{arm}_sign_test_p_one_sided"] = _sign_p(
            only_rescue, only_base)
    for arm in ("correct", "nonsense", "guard"):
        out[f"n_{arm}"] = len(arms[arm])
        out[f"{arm}_identical"] = sum(
            _identical(index, query) for query, _t in arms[arm])
    latencies_ms.sort()
    out["rescue_p95_ms"] = latencies_ms[
        min(len(latencies_ms) - 1,
            int(math.ceil(0.95 * len(latencies_ms))) - 1)]
    out["gate_pass"] = all(
        out[f"{arm}_delta"] >= 0.50
        and out[f"{arm}_sign_test_p_one_sided"] < 0.01
        and out[f"{arm}_only_baseline"] == 0
        for arm in ("word_query", "symbol_query",
                    "decimal_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
