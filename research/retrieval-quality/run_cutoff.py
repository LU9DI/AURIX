"""Minimum-score cutoff sweep for hybrid retrieval (HashingEmbedder).

Origin: research/retrieval-quality/README.md — "um corte de score mínimo no
modo híbrido, medidos contra estes números" was the recorded next step after
the hard-paraphrase run. Hybrid mode returns every candidate scored, so an
unrelated query still gets the least-unrelated records back; this sweep
measures what a ``min_score`` cutoff buys and costs on the same 10-fact
corpus and 20 hard queries as ``run_hard.py``, plus 5 negative queries with
no relevant fact in the corpus (the false-positive case a cutoff exists
for).

Honest limits: synthetic, labelled by construction, threshold fitted on the
same cases it is measured on — this calibrates the mechanism and shows the
tradeoff shape, it does not prove 0.21 generalises. The cutoff is
embedder- and lexical_weight-dependent (mapped cosine puts unrelated pairs
near 0.5), so ``retrieve_memories`` keeps ``min_score=0`` by default.
"""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from run_hard import FACTS, MORPHOLOGICAL, SYNONYM

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.hash_embedder import HashingEmbedder
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory

NEGATIVE = [
    "quantum chromodynamics lattice gauge",
    "sourdough bread baking recipe oven",
    "photosynthesis chlorophyll sunlight leaves",
    "stock market dividend portfolio bonds",
    "volcano eruption magma tectonic plates",
]
THRESHOLDS = [0.0, 0.18, 0.19, 0.20, 0.21, 0.22, 0.24]


def main() -> None:
    embedder = HashingEmbedder()
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-cutoff-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = {label: store.add("bench", content) for label, content in FACTS}
        subsets = {"morphological": MORPHOLOGICAL, "synonym": SYNONYM}
        sweep: dict[str, dict[str, object]] = {}
        for threshold in THRESHOLDS:

            def hybrid(query: str, k: int, _t: float = threshold) -> list[int]:
                return [
                    r["id"]
                    for r in retrieve_memories(
                        store,
                        query,
                        scope="bench",
                        limit=k,
                        embedder=embedder,
                        min_score=_t,
                    )
                ]

            entry: dict[str, object] = {}
            for name, queries in subsets.items():
                cases = [
                    {"query": q, "relevant": [ids[labels[0]]]} for q, labels in queries
                ]
                entry[name] = evaluate_retrieval(hybrid, cases, k=3)
            returned = [len(hybrid(query, 3)) for query in NEGATIVE]
            entry["negative"] = {
                "queries": len(NEGATIVE),
                "returned_per_query": returned,
                "false_positives_total": sum(returned),
            }
            sweep[str(threshold)] = entry
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            "same 10-fact corpus and 20 hard queries as run_hard.py, k=3, "
            "hybrid HashingEmbedder default lexical_weight=0.65, plus 5 "
            "negative queries with no relevant fact; min_score sweep"
        ),
        "negative_queries": NEGATIVE,
        "sweep": sweep,
        "limitations": [
            (
                "Synthetic, labelled by construction; threshold fitted and "
                "measured on the same cases."
            ),
            (
                "Cutoff is embedder- and lexical_weight-dependent; 0.21 is a "
                "calibration for this embedder, not a universal default."
            ),
            (
                "Synonym hits below the cutoff are mostly substring accidents; "
                "dropping them is the measured cost, not lost semantics."
            ),
        ],
    }
    out = Path(__file__).with_name("results-cutoff-2026-12-11.json")
    out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for threshold, entry in sweep.items():
        morph, syn, neg = entry["morphological"], entry["synonym"], entry["negative"]
        print(
            f"min_score={threshold}: morph R@3={morph['recall_at_k']} "
            f"MRR={morph['mrr']} | syn R@3={syn['recall_at_k']} MRR={syn['mrr']} "
            f"| negative false_positives={neg['false_positives_total']}/15"
        )
    print(f"-> {out.name}")


if __name__ == "__main__":
    main()
