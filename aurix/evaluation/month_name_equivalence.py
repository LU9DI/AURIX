"""Pre-registered synthetic month name/number fixture.

NEW synthetic data, deterministic; spent holdouts
untouched. Gate frozen BEFORE first execution
(docs/MONTH_NAME_EQUIVALENCE.md, sha256
103b266c0263738d6cc1c683f62bf48777dd4ff9f0a549158496a55fc7703702,
recorded in MANIFEST-night48.md): name_query /
abbrev_query / numeric_query / year_query Recall@10
delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Repeaters share only the context token (boosted) so
partial match cannot identify targets. Staging has no
repo clone, so a tiny standalone AND/relaxed index
stands in for ContentIndex (same
search/vocabulary_report surface); re-check against
the live API before publication. Synthetic only;
promotion = real corpus + Lucas.
"""

from __future__ import annotations

import itertools
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.month_name_equivalence import (
    search_month_name_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("relatorio", "calendario", "agenda", "prazo")
# (full name, abbreviation) for the 12 declared rows.
_ROWS = (
    ("janeiro", "jan"), ("fevereiro", "fev"),
    ("marco", "mar"), ("abril", "abr"),
    ("maio", "mai"), ("junho", "jun"),
    ("julho", "jul"), ("agosto", "ago"),
    ("setembro", "set"), ("outubro", "out"),
    ("novembro", "nov"), ("dezembro", "dez"))

GUARD_QUERIES = (
    "janeiro",                      # no context
    "jan",                          # no context
    "mes 1",                        # no outside context
    "mes 01",                       # no outside context
    "relatorio mes 13",             # off-table, no snap
    "relatorio mes 0",              # off-table
    "relatorio mes 00",             # off-table
    "relatorio mes 001",            # long spelling
    "relatorio mes 1,0",            # decimal refused
    "relatorio mes um",             # spelled, no form
    "relatorio janeiro fevereiro",  # two names
    "relatorio janeiro mes 2",      # name + number
    "relatorio mes 1 mes 2",        # two numbers
    "calendario rio de janeiro",    # place sense
    "relatorio marco antonio",      # person sense
    "agenda maio nome",             # person sense
    "relatorio janeiro 15",         # leftover day
    "relatorio janeiro 1899",       # year out of range
    "relatorio janeiro 2100",       # year out of range
    "relatorio janeiro 2024 2025",  # two years
    "relatorio 1",                  # bare number, no form
    "relatorio janero",             # typo, no form
    "praia janeiro calendario",     # place sense
    "cidade marco calendario",      # place sense
    "relatorio dezembro 99",        # leftover number
    "mes",                          # no month
    "relatorio mes",                # no month
    "vencimento set praia",         # place sense
    "agenda out oceano",            # place sense
)


def _tokens(text: str) -> list[str]:
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()
    return _TOKEN_RE.findall(folded)


class TinyIndex:
    """Standalone AND/relaxed index for the staging gate."""

    def __init__(self) -> None:
        self._docs: list[dict[str, Any]] = []
        self._vocab: set[str] = set()

    def register(self, source: str, doc_id: str, *,
                 title: str, body: str) -> None:
        counts = Counter(_tokens(title) + _tokens(body))
        self._vocab.update(counts)
        self._docs.append({"source": source, "id": doc_id,
                           "counts": counts})

    def vocabulary_report(self, query: str) -> dict:
        return {"oov_terms": [t for t in _tokens(query)
                              if t not in self._vocab]}

    def search(self, query: str, *, limit: int = 10,
               ranking: str = "current",
               candidates: str = "relaxed"
               ) -> list[dict[str, Any]]:
        terms = list(dict.fromkeys(_tokens(query)))
        hits = []
        for doc in self._docs:
            present = [t for t in terms
                       if doc["counts"].get(t)]
            if candidates == "and" and len(present) < len(terms):
                continue
            if not present:
                continue
            score = sum(doc["counts"][t] for t in present)
            hits.append((-score, doc["id"],
                         {"source": doc["source"],
                          "id": doc["id"], "score": score}))
        hits.sort(key=lambda h: (h[0], h[1]))
        return [h[2] for h in hits[:limit]]


def _base_index() -> TinyIndex:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral item{i}")
    for ctx in CONTEXTS + ("vencimento",):
        for i in range(30):
            index.register(
                "syn", f"repeater-{ctx}-{i}",
                title=f"{ctx} {ctx}",
                body=f"{ctx} registro geral")
    return index


def _arm(pairs, prefix):
    """pairs: (query_form, doc_form, ctx) triples."""
    index = _base_index()
    out = []
    for idx, (query_form, doc_form, ctx) in enumerate(pairs):
        doc_id = f"{prefix}-doc-{idx}"
        index.register("syn", doc_id, title="registro",
                       body=f"{doc_form} {ctx} lote")
        out.append((f"{query_form} {ctx}", doc_id))
    return index, out


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}
    arms["name_query"] = _arm(
        [(name, f"mes {i + 1}", ctx)
         for i, (name, _a) in enumerate(_ROWS)
         for ctx in [CONTEXTS[i % len(CONTEXTS)]]],
        "name")
    arms["abbrev_query"] = _arm(
        [(abbrev, name, ctx)
         for i, (name, abbrev) in enumerate(_ROWS)
         for ctx in [CONTEXTS[i % len(CONTEXTS)]]],
        "abbrev")
    arms["numeric_query"] = _arm(
        [(f"mes {i + 1}", name, ctx)
         for i, (name, _a) in enumerate(_ROWS)
         for ctx in [CONTEXTS[i % len(CONTEXTS)]]],
        "numeric")
    arms["year_query"] = _arm(
        [(f"{name} 2024", f"mes {i + 1} 2024",
          "vencimento")
         for i, (name, _a) in enumerate(_ROWS)],
        "year")

    index = _base_index()
    cases = []
    for idx, ((name, _a), ctx) in enumerate(
            zip(_ROWS, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"{name} {ctx} {ctx}")
        cases.append((f"{name} {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"janeiro {ctx}", None) for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("name_query", "abbrev_query",
                "numeric_query", "year_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_month_name_equivalence(
                index, query, limit=10)
            if arm in _RESCUE_ARMS:
                latencies.append(
                    (time.perf_counter() - start) * 1000)
            base_ids = [h["id"] for h in baseline]
            rescue_ids = [h["id"] for h in rescued]
            if target is not None:
                base_hits += target in base_ids
                rescue_hits += target in rescue_ids
                only_base += (target in base_ids
                              and target not in rescue_ids)
            identical += base_ids == rescue_ids
        n = len(cases)
        entry: dict[str, Any] = {"n": n, "identical": identical}
        if arm in _RESCUE_ARMS or arm == "correct":
            entry["baseline_recall@10"] = base_hits / n
            entry["rescue_recall@10"] = rescue_hits / n
            entry["delta"] = (rescue_hits - base_hits) / n
            entry["only_baseline"] = only_base
            wins = rescue_hits - base_hits + only_base
            discordant = wins + only_base
            entry["sign_p"] = (
                sum(math.comb(discordant, k)
                    for k in range(wins, discordant + 1))
                / 2 ** discordant if discordant else 1.0)
        report[arm] = entry
    latencies.sort()
    report["rescue_p95_ms"] = latencies[
        min(len(latencies) - 1,
            math.ceil(0.95 * len(latencies)) - 1)]
    report["pass"] = (
        all(report[a]["delta"] >= 0.50
            and report[a]["sign_p"] < 0.01
            and report[a]["only_baseline"] == 0
            for a in _RESCUE_ARMS)
        and all(report[a]["identical"] == report[a]["n"]
                for a in ("correct", "nonsense", "guard"))
        and report["rescue_p95_ms"] < 80)
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(run_gate(), indent=2))
