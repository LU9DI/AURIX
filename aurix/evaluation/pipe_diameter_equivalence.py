"""Pre-registered synthetic pipe diameter fixture.
Gate frozen BEFORE first execution
(docs/PIPE_DIAMETER_EQUIVALENCE.md, sha256
04488e071d8afe15421812b12b25ee3756790feeedde9bdbd650e2bde537345f):
mm/dn/inch/glued Recall@10 delta >= +0.50, sign p < 0.01,
no baseline-only, correct/nonsense/guard identical,
rescue p95 < 80 ms. Synthetic only; spent holdouts
untouched; tiny standalone index stands in for
ContentIndex (no clone in staging; pytest absent).
Promotion = real corpus + Lucas."""
from __future__ import annotations
import math, re, time, unicodedata
from collections import Counter
from typing import Any
from aurix.pipe_diameter_equivalence import search_pipe_diameter_equivalence
_TOKEN_RE=re.compile(r"[^\W_]+",re.UNICODE)
CONTEXTS=("cano","tubo")
# (mm form, dn form, inch form, glued form)
_ROWS=(("20 mm","dn15","1 2 polegada","20mm"),
       ("25 mm","dn20","3 4 polegada","25mm"),
       ("32 mm","dn25","1 polegada","32mm"),
       ("40 mm","dn32","1 1 4 polegada","40mm"),
       ("50 mm","dn40","1 1 2 polegada","50mm"),
       ("60 mm","dn50","2 polegadas","60mm"))
GUARD_QUERIES=(
 "20 mm","dn15","1 2 polegada","20mm",          # no context
 "cano 22 mm","cano dn18","cano 5 8 polegada", # off-table, no snap
 "cano 20,5 mm",                                # decimal refused
 "cano 20 mm 25 mm","cano dn15 dn20",           # two sizes
 "cano 20 mm esgoto","tubo 50 mm esgoto",       # sewer convention
 "cano 20 mm fio","cano 20 mm cabo awg",        # wire sense
 "cano 20 mm tela","cano 20 mm parafuso rosca", # other senses
 "cano 20 mm 3 metros",                         # leftover digit
 "cano meia polegada",                          # spelled, no form
 "cano 20",                                     # bare number
 "cano dn",                                     # no size
 "cano 200 mm","cano dn150",                    # off-table large
 "pvc 3 4",                                     # no polegada unit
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
    for ctx in CONTEXTS + ("pvc","joelho"):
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


def build_arms():
    arms={}
    def pairs(qi,di):
        return [(_ROWS[i][qi],_ROWS[i][di],ctx) for i in range(6) for ctx in CONTEXTS]
    arms["mm_query"]=_arm(pairs(0,1),"mm")
    arms["dn_query"]=_arm(pairs(1,2),"dn")
    arms["inch_query"]=_arm(pairs(2,0),"inch")
    arms["glued_query"]=_arm(pairs(3,1),"glued")
    index=_base_index(); cases=[]
    for idx,((mm,_d,_i,_g),ctx) in enumerate(
            [(r,c) for r in _ROWS for c in CONTEXTS]):
        doc_id=f"correct-doc-{idx}"
        index.register("syn",doc_id,title=ctx,body=f"{mm} {ctx} {ctx}")
        cases.append((f"{mm} {ctx}",doc_id))
    arms["correct"]=(index,cases)
    arms["nonsense"]=(_base_index(),[(f"cano dn15 {c}",None) for c in ("cano","tubo","pvc","joelho")])
    arms["guard"]=(_base_index(),[(q,None) for q in GUARD_QUERIES])
    return arms

_RESCUE_ARMS = ("mm_query", "dn_query",
                "inch_query", "glued_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_pipe_diameter_equivalence(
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
