"""Pre-registered synthetic ISBN equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/ISBN_EQUIVALENCE.md): isbn10/isbn13/grouped arms
Recall@10 delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Synthetic ISBNs only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.isbn_equivalence import search_isbn_equivalence


def _isbn(i: int, offset: int) -> tuple[str, str, str]:
    # Fixture's own check-digit arithmetic, written here
    # independently of the module: ISBN-10 mod-11 (X=10),
    # ISBN-13 mod-10 with 1/3 weights, 978 conversion.
    core = "85" + f"{1000000 + offset * 100000 + i * 137:07d}"
    total10 = sum((10 - k) * int(d) for k, d in enumerate(core))
    value10 = (11 - total10 % 11) % 11
    check10 = "x" if value10 == 10 else str(value10)
    first12 = "978" + core
    total13 = sum(int(d) * (1 if k % 2 == 0 else 3)
                  for k, d in enumerate(first12))
    check13 = str((10 - total13 % 10) % 10)
    return core, core + check10, first12 + check13


def _hyphen10(core: str, isbn10: str) -> str:
    return f"{core[:2]}-{core[2:5]}-{core[5:9]}-{isbn10[9]}"


def _hyphen13(core: str, isbn13: str) -> str:
    return (f"978-{core[:2]}-{core[2:5]}-{core[5:9]}"
            f"-{isbn13[12]}")


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for i in range(30):
        index.register("syn", f"repeater-{i}",
                       title="livro livro livro",
                       body="livro contexto geral")
    arms: dict[str, list] = {"isbn10_query": [],
                             "isbn13_query": [],
                             "grouped_query": [], "correct": []}
    for i in range(20):
        core, isbn10, isbn13 = _isbn(i, 0)
        index.register("syn", f"isbn13-{i}",
                       title=f"{isbn13} livro",
                       body=f"livro registro detalhe{i}")
        arms["isbn10_query"].append(
            (f"{_hyphen10(core, isbn10)} livro", f"isbn13-{i}"))
        arms["correct"].append(
            (f"{isbn13} livro", f"isbn13-{i}"))
        core, isbn10, isbn13 = _isbn(i, 2)
        index.register("syn", f"isbn10-{i}",
                       title=f"{isbn10} livro",
                       body=f"livro registro detalhe{i}")
        arms["isbn13_query"].append(
            (f"{_hyphen13(core, isbn13)} livro", f"isbn10-{i}"))
        core, isbn10, isbn13 = _isbn(i, 4)
        index.register(
            "syn", f"grouped-{i}",
            title=(f"isbn 978 {core[:2]} {core[2:5]} "
                   f"{core[5:9]} {isbn13[12]} livro"),
            body=f"livro registro detalhe{i}")
        arms["grouped_query"].append(
            (f"isbn {isbn13} livro", f"grouped-{i}"))
    arms["nonsense"] = []
    for i in range(10):
        core, _isbn10, isbn13 = _isbn(i, 8)
        arms["nonsense"].append(
            (f"{_hyphen13(core, isbn13)} livro", None))
    core, isbn10, isbn13 = _isbn(0, 0)
    # Bare-concat guard needs a digit check: an X check is
    # book-distinctive and accepted by design, so pick the
    # first corpus ISBN-10 whose check digit is numeric.
    bare10 = next(_isbn(i, 0)[1] for i in range(20)
                  if _isbn(i, 0)[1][9] != "x")
    wrong13 = isbn13[:12] + str((int(isbn13[12]) + 1) % 10)
    placeholder_core = "111111111"
    total10 = sum((10 - k) * int(d)
                  for k, d in enumerate(placeholder_core))
    value10 = (11 - total10 % 11) % 11
    placeholder = placeholder_core + (
        "x" if value10 == 10 else str(value10))
    arms["guard"] = [(q, None) for q in (
        f"{_hyphen13(core, wrong13)} livro",
        f"issn {_hyphen13(core, isbn13)} livro",
        f"cpf {_hyphen13(core, isbn13)} livro",
        f"doi {_hyphen13(core, isbn13)} livro",
        f"{bare10} livro",
        f"{isbn10[:2]} {isbn10[2:6]} {isbn10[6:]} livro",
        "isbn 85-123-456 livro",
        f"isbn-10 {isbn13} livro",
        f"isbn {placeholder} livro",
        f"{isbn13}5 livro",
        f"977{core}{isbn13[12]} livro",
        "livro")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_isbn_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("isbn_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["isbn_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("isbn10_query", "isbn13_query", "grouped_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_isbn_equivalence(index, query,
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
        for arm in ("isbn10_query", "isbn13_query",
                    "grouped_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
