"""Pre-registered synthetic informal-abbreviation fixture.

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna/SQuAD sets are not touched.  Arms over the
same index (30 exact-context repeaters per context bury the
target under the relaxed baseline):

- abbrev (20): document full form, query abbreviation;
- reverse (20): document abbreviation, query full form;
- multiword (10): pfv/dnv <-> por favor/de novo, both ways;
- correct (20): verbatim full-form query (no-regression arm --
  identical to baseline);
- nonsense (20): abbreviation + mismatched context (harm arm --
  identical, zero rescued);
- guard (10): ambiguous pq/mt/obg/num/q (identical, never
  transformed).

Gate frozen BEFORE first execution
(docs/INFORMAL_ABBREVIATION.md): abbrev/reverse/multiword target
Recall@10 delta >= +0.50 vs relaxed baseline, one-sided paired
sign test p < 0.01 per arm, no baseline-only case,
correct/nonsense/guard identical, rescue p95 < 80 ms/query.
Synthetic evidence only measures the mechanism; promotion needs
a real consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.informal_abbreviation import search_informal_abbreviation

# 20 single-word pairs (abbreviation, full form), accent-folded.
_PAIRS = (
    ("vc", "voce"), ("vcs", "voces"), ("tbm", "tambem"),
    ("hj", "hoje"), ("amh", "amanha"), ("qdo", "quando"),
    ("dps", "depois"), ("agr", "agora"), ("msg", "mensagem"),
    ("tel", "telefone"), ("cmg", "comigo"), ("ctg", "contigo"),
    ("flw", "falou"), ("vlw", "valeu"), ("blz", "beleza"),
    ("msm", "mesmo"), ("ngm", "ninguem"), ("algm", "alguem"),
    ("bjs", "beijos"), ("tds", "todos"),
)
_MULTI = (("pfv", "por favor"), ("dnv", "de novo"))


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    arms: dict[str, list] = {"abbrev": [], "reverse": [],
                             "multiword": [], "correct": []}

    def add(doc: str, text: str, ctx: str) -> None:
        for i in range(30):
            index.register("syn", f"repeater-{ctx}-{i}",
                           title=f"{ctx} {ctx} {ctx}",
                           body=f"{ctx} contexto geral")
        index.register("syn", doc, title=f"{text} {ctx}",
                       body=f"{ctx} registro detalhe")

    for i, (abbr, full) in enumerate(_PAIRS):
        ctx_a, ctx_r = f"assunto{i}", f"tema{i}"
        add(f"abbrev-{i}", full, ctx_a)
        arms["abbrev"].append((f"{abbr} {ctx_a}", f"abbrev-{i}"))
        arms["correct"].append((f"{full} {ctx_a}", f"abbrev-{i}"))
        add(f"reverse-{i}", abbr, ctx_r)
        arms["reverse"].append((f"{full} {ctx_r}", f"reverse-{i}"))
    for j, (abbr, full) in enumerate(_MULTI):
        for k in range(5):
            ctx = f"pedido{j}{k}"
            if k % 2 == 0:  # doc full, query abbreviation
                add(f"multi-{j}-{k}", full, ctx)
                arms["multiword"].append(
                    (f"{abbr} {ctx}", f"multi-{j}-{k}"))
            else:  # doc abbreviation, query full phrase
                add(f"multi-{j}-{k}", abbr, ctx)
                arms["multiword"].append(
                    (f"{full} {ctx}", f"multi-{j}-{k}"))
    arms["nonsense"] = [
        (f"{_PAIRS[i][0]} assunto{(i + 1) % 20}", None)
        for i in range(20)]
    arms["guard"] = [
        (f"{bad} assunto{i}", None)
        for i, bad in enumerate(
            ("pq", "mt", "obg", "num", "q") * 2)]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_informal_abbreviation(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("informal_abbreviation",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["informal_abbreviation"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("abbrev", "reverse", "multiword"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_informal_abbreviation(index, query,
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
    return out
