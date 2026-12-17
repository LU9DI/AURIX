"""Pre-registered synthetic exclude-before-relaxed fixture.

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 self/counter
topics: a 30-term self document used as the query (ArguAna
shape), a counter sharing 15 terms.  Baseline arm is the
current procedure -- search, then remove self post-hoc, which
empties the result because AND={self} never triggers the
relaxed fallback.  Opt-in arm excludes self before candidate
generation.  Controls: 20 queries excluding an id absent from
the results (must be identical), 20 no-rescue queries whose
self document shares no term with any other (must stay empty).

Gate frozen BEFORE first execution
(docs/EXCLUDE_BEFORE_RELAXED.md): counter Recall@10 delta
>= +0.50, one-sided paired sign test p < 0.01 with zero
baseline-only cases, controls identical 20/20, no-rescue empty
20/20, p95 latency < 80 ms/query.  Synthetic evidence only
measures the mechanism; promotion needs a real consenting
corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex

N_TOPICS = 40
N_CONTROL = 20
N_NO_RESCUE = 20
_GENERIC = "contexto geral registro arquivo nota processo"


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"{_GENERIC} item{i}")
    topics = []
    for i in range(N_TOPICS):
        terms = [f"topico{i}termo{j}" for j in range(30)]
        index.register("syn", f"self-{i}", title=f"argumento{i}",
                       body=" ".join(terms))
        index.register("syn", f"counter-{i}", title=f"replica{i}",
                       body=" ".join(terms[:15]
                                     + [f"contra{i}x{j}"
                                        for j in range(15)]))
        topics.append((" ".join(terms), f"self-{i}",
                       f"counter-{i}"))
    controls = []
    for i in range(N_CONTROL):
        index.register("syn", f"ctrl-{i}", title=f"controle{i}",
                       body=f"ctrltema{i} ctrlnucleo{i} {_GENERIC}")
        controls.append((f"ctrltema{i} ctrlnucleo{i}",
                         f"absent-{i}"))
    no_rescue = []
    for i in range(N_NO_RESCUE):
        terms = [f"isolado{i}termo{j}" for j in range(30)]
        index.register("syn", f"isolated-{i}",
                       title=f"isolado{i}", body=" ".join(terms))
        no_rescue.append((" ".join(terms), f"isolated-{i}"))
    return index, {"topics": topics, "controls": controls,
                   "no_rescue": no_rescue}


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    base_ok = opt_ok = only_opt = only_base = 0
    base_empty = 0
    latencies_ms = []
    for query, self_id, counter_id in arms["topics"]:
        base = [h for h in index.search(query, limit=10)
                if h["id"] != self_id]
        start = time.perf_counter()
        hits = index.search(query, limit=10,
                            exclude=[("syn", self_id)])
        latencies_ms.append((time.perf_counter() - start) * 1000)
        base_empty += not base
        b = counter_id in {h["id"] for h in base}
        m = counter_id in {h["id"] for h in hits}
        base_ok += b
        opt_ok += m
        only_opt += m and not b
        only_base += b and not m
    control_identical = sum(
        index.search(q, limit=10, exclude=[("syn", absent)])
        == index.search(q, limit=10)
        for q, absent in arms["controls"])
    no_rescue_empty = sum(
        not index.search(q, limit=10, exclude=[("syn", self_id)])
        for q, self_id in arms["no_rescue"])
    discordant = only_opt + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_opt, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_topics": len(arms["topics"]),
        "baseline_empty": base_empty,
        "baseline_recall_at_10": base_ok / len(arms["topics"]),
        "exclude_recall_at_10": opt_ok / len(arms["topics"]),
        "delta": (opt_ok - base_ok) / len(arms["topics"]),
        "only_exclude": only_opt,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "control_identical": control_identical,
        "n_control": len(arms["controls"]),
        "no_rescue_empty": no_rescue_empty,
        "n_no_rescue": len(arms["no_rescue"]),
        "exclude_p95_ms": p95,
    }
