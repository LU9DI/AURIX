"""Pre-registered synthetic bank code/name fixture.

NEW synthetic data, deterministic; spent holdouts
untouched. Gate frozen BEFORE first execution
(docs/BANK_CODE_EQUIVALENCE.md, sha256
9a76e51b58ee29b35be216146b4907bc7fbd2967fb3b697c650906c849ba7f26,
recorded in MANIFEST-night47.md): code_query /
name_query / febraban_query / alias_query Recall@10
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

from aurix.bank_code_equivalence import (
    search_bank_code_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("transferencia", "ted", "codigo", "banco")
# (code, primary name) for the 12 declared rows.
_ROWS = (
    ("001", "banco do brasil"), ("033", "santander"),
    ("077", "inter"), ("104", "caixa economica"),
    ("136", "unicred"), ("237", "bradesco"),
    ("260", "nubank"), ("341", "itau"),
    ("422", "safra"), ("655", "bv"),
    ("748", "sicredi"), ("756", "sicoob"))
# Declared secondary name forms (6 rows x 2 rounds).
_ALIASES = (
    ("033", "santander brasil"),
    ("077", "banco inter"),
    ("104", "caixa economica federal"),
    ("260", "nu pagamentos"),
    ("341", "itau unibanco"),
    ("655", "votorantim"))

GUARD_QUERIES = (
    "341",                          # no context
    "itau",                         # no context
    "inter",                        # no context
    "safra",                        # no context
    "banco do brasil",              # name alone, no ctx
    "caixa economica federal",      # name alone, no ctx
    "banco 999",                    # undeclared code
    "banco 238",                    # off-table, no snap
    "banco 002",                    # undeclared code
    "banco 01",                     # short spelling
    "banco 1",                      # short spelling
    "banco 33",                     # missing leading zero
    "banco 0341",                   # long spelling
    "banco 341,0",                  # decimal refused
    "banco 341 237",                # two codes
    "banco itau bradesco",          # two names
    "banco 341 bradesco",           # code + name
    "banco itau agencia",           # account sense
    "banco 341 conta",              # account sense
    "banco itau acoes",             # stock sense
    "banco 341 reais",              # amount sense
    "banco safra soja",             # harvest sense
    "banco caixa",                  # bare caixa, no form
    "banco 341 cpf",                # other code system
    "banco 341 ddd",                # other code system
    "banco itau 2024",              # leftover number
    "banco trezentos",              # spelled, no form
    "transferencia 260 cartao",     # card sense
    "banco nu",                     # bare nu, no form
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
    for ctx in CONTEXTS + ("febraban",):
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
    arms["code_query"] = _arm(
        [(code, name, ctx) for (code, name), ctx in
         zip(_ROWS, itertools.cycle(CONTEXTS))], "code")
    arms["name_query"] = _arm(
        [(name, code, ctx) for (code, name), ctx in
         zip(_ROWS, itertools.cycle(CONTEXTS))], "name")
    arms["febraban_query"] = _arm(
        [(code, name, "febraban") for code, name in _ROWS],
        "feb")
    arms["alias_query"] = _arm(
        [(alias, code, ctx) for (code, alias), ctx in
         zip(_ALIASES * 2, itertools.cycle(CONTEXTS))],
        "alias")

    index = _base_index()
    cases = []
    for idx, ((code, name), ctx) in enumerate(
            zip(_ROWS, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"{name} {ctx} {ctx}")
        cases.append((f"{name} {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"341 {ctx}", None) for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("code_query", "name_query",
                "febraban_query", "alias_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_bank_code_equivalence(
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
