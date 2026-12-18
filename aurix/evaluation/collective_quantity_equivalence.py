"""Pre-registered synthetic collective-quantity fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/COLLECTIVE_QUANTITY_EQUIVALENCE.md): word_query/
numeric_query Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Repeaters share only the noun (boosted) so
partial match cannot identify targets.  Staging has no repo
clone, so a tiny standalone AND/relaxed index stands in for
ContentIndex (same search/vocabulary_report surface);
re-check against the live API before publication.
Synthetic only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.collective_quantity_equivalence import (
    _FORMS, search_collective_quantity_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
VALUES = tuple(_FORMS)  # 14 table values
NOUNS = ("ovos", "rosas", "laranjas", "bananas", "limoes",
         "macas", "peras", "uvas", "morangos", "tomates",
         "cebolas", "batatas", "cenouras", "paes")
assert len(NOUNS) == len(VALUES)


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


GUARD_QUERIES = (
    "quanto custa a duzia",         # no following noun
    "12",                           # bare numeral
    "duzia de ovos e dezena de rosas",  # two quantities
    "12 meses",                     # time noun
    "100 dias",                     # time noun
    "duzia de anos",                # time noun, word form
    "100 reais",                    # money noun
    "50 dolares",                   # money noun
    "100 kg",                       # measure noun
    "casa das dezenas",             # place-value context
    "unidade dezena centena",       # place-value context
    "13 ovos",                      # off-table, no snap
    "quatro centenas de ovos",      # 400 not in table
    "meia dezena de ovos",          # not a table form
    "1,5 duzia de ovos",            # decimal multiplier
    "duzia de ovos 2026",           # leftover number
)


def _base_index() -> TinyIndex:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral item{i}")
    for noun in NOUNS:
        for i in range(30):
            index.register(
                "syn", f"repeater-{noun}-{i}",
                title=f"{noun} {noun}",
                body=f"{noun} registro geral")
    return index


def _word(value: int) -> str:
    return _FORMS[value][0]


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}

    index = _base_index()
    cases = []
    for value, noun in zip(VALUES, NOUNS):
        doc_id = f"numeric-doc-{value}"
        index.register("syn", doc_id, title="registro",
                       body=f"{value} {noun}")
        cases.append((f"{_word(value)} de {noun}", doc_id))
    arms["word_query"] = (index, cases)

    index = _base_index()
    cases = []
    for value, noun in zip(VALUES, NOUNS):
        doc_id = f"word-doc-{value}"
        index.register("syn", doc_id, title="registro",
                       body=f"{_word(value)} de {noun}")
        cases.append((f"{value} {noun}", doc_id))
    arms["numeric_query"] = (index, cases)

    index = _base_index()
    cases = []
    for value, noun in zip(VALUES, NOUNS):
        doc_id = f"correct-doc-{value}"
        index.register(
            "syn", doc_id, title=noun,
            body=f"{_word(value)} de {noun} {noun}")
        cases.append((f"{_word(value)} de {noun}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"{_word(v)} de {n}", None)
        for v, n in zip(VALUES, NOUNS)])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("word_query", "numeric_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_collective_quantity_equivalence(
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
