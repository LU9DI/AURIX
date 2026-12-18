"""Pre-registered synthetic GLP cylinder fixture.

NEW synthetic data, deterministic; spent holdouts
untouched. Gate frozen BEFORE first execution
(docs/GLP_CYLINDER_EQUIVALENCE.md, sha256
86998982a8ae19d9857eafeb5271bdd238d8b5fb4942fe22c01a5ca320005baa,
recorded in MANIFEST-night46.md): code_query /
mass_query / spaced_code_query / quilos_query
Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical,
rescue p95 < 80 ms. Repeaters share only the context
token (boosted) so partial match cannot identify
targets. Staging has no repo clone, so a tiny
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

from aurix.glp_cylinder_equivalence import (
    search_glp_cylinder_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("botijao", "gas", "glp", "cozinha")
_TABLE = (5, 8, 13, 20, 45, 90)

GUARD_QUERIES = (
    "p13",                          # no context
    "13 kg",                        # no context
    "botijao 13",                   # bare number refused
    "botijao p",                    # bare system refused
    "botijao p7",                   # undeclared code
    "botijao p2 camping",           # camping code/use
    "botijao p10",                  # off-table, no snap
    "botijao 10 kg",                # off-table mass
    "botijao 15 quilos",            # off-table mass
    "botijao 13,5 kg",              # decimal refused
    "botijao p013",                 # leading zero
    "botijao 013 kg",               # leading zero
    "botijao p0",                   # zero
    "botijao p13 p45",              # two cylinders
    "botijao p13 45 kg",           # two expressions
    "botijao oxigenio p13",         # other gas
    "cilindro acetileno 13 kg gas",  # other gas
    "botijao p13 solda",            # other use
    "botijao p13 lampiao",          # other use
    "botijao 13 gramas gas",        # other mass system
    "botijao p13 litros",           # other system
    "botijao p13 preco",            # price sense
    "botijao treze quilos",         # spelled number
    "botijao p13 2024",             # leftover number
    "botijao p13 kg",               # leftover system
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


def _cases(query_form, doc_form):
    # 6 table rows x 2 rounds; contexts cycle so each
    # (value, context) pair is unique within the arm.
    return [(query_form(kg), doc_form(kg))
            for kg in _TABLE * 2]


_CODE_CASES = _cases(lambda kg: f"p{kg}",
                     lambda kg: f"{kg} kg")
_MASS_CASES = _cases(lambda kg: f"{kg} kg",
                     lambda kg: f"p{kg}")
_SPACED_CASES = _cases(lambda kg: f"p {kg}",
                       lambda kg: f"{kg}kg")
_QUILOS_CASES = _cases(lambda kg: f"{kg} quilos",
                       lambda kg: f"p{kg}")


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
    arms["code_query"] = _arm(_CODE_CASES, "code")
    arms["mass_query"] = _arm(_MASS_CASES, "mass")
    arms["spaced_code_query"] = _arm(_SPACED_CASES, "spc")
    arms["quilos_query"] = _arm(_QUILOS_CASES, "qui")

    index = _base_index()
    cases = []
    for idx, (kg, ctx) in enumerate(
            zip(_TABLE * 2, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"p{kg} {ctx} {ctx}")
        cases.append((f"p{kg} {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"p13 {ctx}", None) for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("code_query", "mass_query",
                "spaced_code_query", "quilos_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_glp_cylinder_equivalence(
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
