"""Pre-registered synthetic AC-capacity fixture.

NEW synthetic data, deterministic; spent holdouts
untouched.  Gate frozen BEFORE first execution
(docs/AC_CAPACITY_EQUIVALENCE.md, sha256
770ad22cc958c860c00e86d9d859a7e2b53624ec33af1c955cdc829e97d8d74c,
recorded in MANIFEST-night43.md): btu_query /
tr_query / kcal_query / mil_query Recall@10 delta
>= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Repeaters share only the context token (boosted) so
partial match cannot identify targets.  Staging has
no repo clone, so a tiny standalone AND/relaxed index
stands in for ContentIndex (same
search/vocabulary_report surface); re-check against
the live API before publication.  Synthetic only;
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

from aurix.ac_capacity_equivalence import (
    search_ac_capacity_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("split", "condicionado", "cassete", "vrf")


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
    "12000 btus",                    # no context
    "1 tr",                          # no context
    "ar 12000 btus",                 # ar is not context
    "split 7000 btus",               # off-table, no snap
    "split 10000 btus",              # off-table
    "split 22000 btus",              # off-table, no snap
    "split 1,2 tr",                  # off-table TR
    "split 3000 kcal",               # off-table kcal
    "split 12000 btus 18000 btus",   # two capacities
    "split 12000",                   # bare number refused
    "split 012000 btus",             # leading zero
    "split 0 btus",                  # zero
    "aquecedor split 12000 btus",    # heating sense
    "piscina split 36000 btus",      # pool heating
    "split 12000 btus quente",       # heating mode
    "climatizador split 9000 btus",  # other appliance
    "geladeira split 12000 btus",    # other appliance
    "split 12000 btus kw",           # power unit refused
    "split 1 tonelada",              # weight sense
    "split peso 1 tonelada de refrigeracao",
    "split 12000 btus preco",        # price sense
    "split doze mil btus",           # spelled number
    "split 12000 btus 220",          # leftover number
)

# (btu, tr text, kcal) — the full closed table; comma
# TR forms in queries/docs simulate real PT-BR texts.
_ROWS = (
    (6000, "0,5", 1512), (9000, "0,75", 2268),
    (12000, "1", 3024), (15000, "1,25", 3780),
    (18000, "1,5", 4536), (21000, "1,75", 5292),
    (24000, "2", 6048), (27000, "2,25", 6804),
    (30000, "2,5", 7560), (36000, "3", 9072),
    (48000, "4", 12096), (60000, "5", 15120))
_BTU_CASES = tuple((f"{btu} btus", f"{tr} tr")
                   for btu, tr, _ in _ROWS)
_TR_CASES = tuple((f"{tr} tr", f"{btu} btus")
                  for btu, tr, _ in _ROWS)
_KCAL_CASES = tuple((f"{kcal} kcal/h", f"{btu} btus")
                    for btu, _, kcal in _ROWS)
_MIL_CASES = tuple((f"{btu // 1000} mil btus", f"{tr} tr")
                   for btu, tr, _ in _ROWS)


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
                       body=f"{doc_form} {ctx} inverter")
        out.append((f"{query_form} {ctx}", doc_id))
    return index, out


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}
    arms["btu_query"] = _arm(_BTU_CASES, "btu")
    arms["tr_query"] = _arm(_TR_CASES, "tr")
    arms["kcal_query"] = _arm(_KCAL_CASES, "kcal")
    arms["mil_query"] = _arm(_MIL_CASES, "mil")

    index = _base_index()
    cases = []
    for idx, ((btu, _, _), ctx) in enumerate(
            zip(_ROWS, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"{btu} btus {ctx} {ctx}")
        cases.append((f"{btu} btus {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"12000 btus {ctx}", None) for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("btu_query", "tr_query", "kcal_query",
                "mil_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_ac_capacity_equivalence(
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
