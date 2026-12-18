"""Pre-registered synthetic gold fineness fixture.
Gate frozen BEFORE first execution
(docs/GOLD_FINENESS_EQUIVALENCE.md, sha256
911a4c65cc36d683a44b7808da34fa4805c3d2e5707473b03eb1d3c28b02513a):
k/quilates/fineness/milesimos Recall@10 delta >= +0.50,
sign p < 0.01, no baseline-only, correct/nonsense/
guard identical, rescue p95 < 80 ms. Synthetic only;
spent holdouts untouched; tiny standalone index stands
in for ContentIndex (no clone in staging; pytest
absent). Promotion = real corpus + Lucas.
"""
from __future__ import annotations
import math, re, time, unicodedata
from collections import Counter
from typing import Any
from aurix.gold_fineness_equivalence import search_gold_fineness_equivalence
_TOKEN_RE=re.compile(r"[^\W_]+",re.UNICODE)
CONTEXTS=("ouro","joia ouro")
# (k form, quilates form, fineness form, milesimos form)
_ROWS=(("10k","10 quilates","417","417 milesimos"),
       ("14k","14 quilates","585","585 milesimos"),
       ("18k","18 quilates","750","750 milesimos"),
       ("22k","22 quilates","916","916 milesimos"),
       ("24k","24 quilates","999","999 milesimos"))
GUARD_QUERIES=(
 "18k","18 quilates","750",                 # no context
 "ouro 12k","ouro 16k","ouro 21k",          # off-table karat
 "ouro 700","ouro 800","ouro 1000",         # off-table fineness
 "ouro 18",                                 # bare, ambiguous
 "ouro 18 5k",                              # fractional
 "ouro 18k 750",                            # two purities
 "ouro 18k folheado","ouro 18k banhado",
 "ouro 18k semijoia","ouro 18k bijuteria",
 "ouro 18k prata","ouro 18k platina",
 "ouro 18 quilates diamante",               # gem weight sense
 "ouro 18 quilates e meio",
 "prata 925",                               # other metal, no ouro
 "ouro quilates",                           # no number
 "ouro 750 18 quilates",                    # two purities
)
def _tokens(text):
    folded="".join(c for c in unicodedata.normalize("NFKD",text) if not unicodedata.combining(c)).lower()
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






def _base_index():
    index=TinyIndex()
    for i in range(300):
        index.register("syn",f"filler-{i}",title=f"geral{i}",body=f"contexto geral item{i}")
    for ctx in CONTEXTS:
        for i in range(30):
            index.register("syn",f"repeater-{ctx}-{i}",title=f"{ctx} {ctx} {ctx} {ctx}",body=f"{ctx} registro geral")
    return index
def _arm(pairs,prefix):
    index=_base_index(); out=[]
    for idx,(qf,df,ctx) in enumerate(pairs):
        doc_id=f"{prefix}-doc-{idx}"
        index.register("syn",doc_id,title="registro",body=f"{df} {ctx} lote")
        out.append((f"{qf} {ctx}",doc_id))
    return index,out
def build_arms():
    arms={}
    def pairs(qi,di): return [(_ROWS[i][qi],_ROWS[i][di],ctx) for i in range(5) for ctx in CONTEXTS]
    arms["k_query"]=_arm(pairs(0,2),"k")
    arms["quilates_query"]=_arm(pairs(1,3),"quilates")
    arms["fineness_query"]=_arm(pairs(2,0),"fineness")
    arms["milesimos_query"]=_arm(pairs(3,1),"milesimos")
    index=_base_index(); cases=[]
    for idx,((kf,_q,_f,_m),ctx) in enumerate([(r,c) for r in _ROWS for c in CONTEXTS]):
        doc_id=f"correct-doc-{idx}"
        index.register("syn",doc_id,title=ctx,body=f"{kf} {ctx} {ctx}")
        cases.append((f"{kf} {ctx}",doc_id))
    arms["correct"]=(index,cases)
    arms["nonsense"]=(_base_index(),[(f"18k {c}",None) for c in CONTEXTS])
    arms["guard"]=(_base_index(),[(q,None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS=("k_query","quilates_query","fineness_query","milesimos_query")
def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_gold_fineness_equivalence(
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
