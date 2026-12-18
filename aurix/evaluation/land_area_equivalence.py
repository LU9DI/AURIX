"""Pre-registered synthetic land-area fixture.

NEW synthetic data, deterministic; spent holdouts
untouched.  Gate frozen BEFORE first execution
(docs/LAND_AREA_EQUIVALENCE.md, sha256
5611fa64db8a6b139c6ef91994a33e4aa85dc1cb32ee7422d507bad097b6d2b4,
recorded in MANIFEST-night45.md): paulista_query /
mineiro_query / hectare_query / attached_query
Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical,
rescue p95 < 80 ms. Repeaters share only the context
token (boosted) so partial match cannot identify
targets.  Staging has no repo clone, so a tiny
standalone AND/relaxed index stands in for
ContentIndex (same search/vocabulary_report surface);
re-check against the live API before publication.
Synthetic only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import itertools
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.land_area_equivalence import (
    search_land_area_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("fazenda", "sitio", "chacara", "terra")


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
    "10 alqueires paulista",       # no context
    "12,1 hectares",               # no context
    "fazenda 10 alqueires",        # bare: ambiguous 2x
    "fazenda 10",                  # bare number refused
    "fazenda 7 alqueires paulista",  # off-table, no snap
    "fazenda 2,5 alqueires paulista",  # half: off-table
    "fazenda 30 hectares",         # off-table ha
    "fazenda 24,3 hectares",       # off-table ha
    "fazenda 24,2 hectares",       # colliding ha: ambiguous
    "fazenda 121 hectares",        # colliding ha
    "fazenda 10 alqueires goiano",  # undeclared qualifier
    "fazenda 10 alqueires baiano",  # undeclared qualifier
    "fazenda 10 alqueires paulista 5 alqueires mineiro",
    "fazenda 010 alqueires paulista",  # leading zero
    "fazenda 0 alqueires paulista",    # zero
    "fazenda 10 alqueires paulista tarefa",  # other system
    "fazenda 12,1 hectares acre",        # other system
    "fazenda 12,1 hectares metro",       # other system
    "fazenda paulista 12,1 hectares",    # origin sense
    "fazenda 10 alqueires paulista preco",  # price sense
    "fazenda dez alqueires paulista",    # spelled number
    "fazenda 10 alqueires paulista 2024",  # leftover number
    "fazenda 10 alqueires paulista mineiro",  # leftover qual.
)

# (qualifier, alqueires, hectares PT-BR spelling).
_PAULISTA = tuple(("paulista", a, h) for a, h in (
    (1, "2,42"), (2, "4,84"), (3, "7,26"), (4, "9,68"),
    (5, "12,1"), (10, "24,2"), (15, "36,3"), (20, "48,4"),
    (25, "60,5"), (30, "72,6"), (50, "121"), (100, "242")))
_MINEIRO = tuple(("mineiro", a, h) for a, h in (
    (1, "4,84"), (2, "9,68"), (3, "14,52"), (4, "19,36"),
    (5, "24,2"), (10, "48,4"), (15, "72,6"), (20, "96,8"),
    (25, "121"), (30, "145,2"), (50, "242"), (100, "484")))
# Hectare values unique to one row (reverse-safe).
_UNIQUE_HA = (
    ("2,42", "1 alqueires paulista"),
    ("7,26", "3 alqueires paulista"),
    ("12,1", "5 alqueires paulista"),
    ("36,3", "15 alqueires paulista"),
    ("60,5", "25 alqueires paulista"),
    ("14,52", "3 alqueires mineiro"),
    ("19,36", "4 alqueires mineiro"),
    ("96,8", "20 alqueires mineiro"),
    ("145,2", "30 alqueires mineiro"),
    ("484", "100 alqueires mineiro"))
_PAULISTA_CASES = tuple(
    (f"{a} alqueires {q}", f"{h} hectares")
    for q, a, h in _PAULISTA)
_MINEIRO_CASES = tuple(
    (f"{a} alqueires {q}", f"{h} hectares")
    for q, a, h in _MINEIRO)
_HECTARE_CASES = tuple((f"{h} hectares", alq)
                       for h, alq in _UNIQUE_HA)
_ATTACHED_CASES = tuple(
    (f"{a}alqueires {q}", f"{h} hectares")
    for q, a, h in _PAULISTA)


def _base_index() -> TinyIndex:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral item{i}")
    for ctx in CONTEXTS:
        for i in range(30):
            index.register(
                "syn", f"repeater-{ctx}-{i}",
                title=f"{ctx} {ctx}",
                body=f"{ctx} registro geral")
    return index


def _arm(cases, prefix):
    index = _base_index()
    out = []
    for idx, ((query_form, doc_form), ctx) in enumerate(
            zip(cases, itertools.cycle(CONTEXTS))):
        doc_id = f"{prefix}-doc-{idx}"
        index.register("syn", doc_id, title="registro",
                       body=f"{doc_form} {ctx} lote")
        out.append((f"{query_form} {ctx}", doc_id))
    return index, out


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}
    arms["paulista_query"] = _arm(_PAULISTA_CASES, "paul")
    arms["mineiro_query"] = _arm(_MINEIRO_CASES, "min")
    arms["hectare_query"] = _arm(_HECTARE_CASES, "ha")
    arms["attached_query"] = _arm(_ATTACHED_CASES, "att")

    index = _base_index()
    cases = []
    for idx, ((q, a, _), ctx) in enumerate(
            zip(_PAULISTA, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"{a} alqueires {q} {ctx} {ctx}")
        cases.append((f"{a} alqueires {q} {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"10 alqueires paulista {ctx}", None)
        for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("paulista_query", "mineiro_query",
                "hectare_query", "attached_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_land_area_equivalence(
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
