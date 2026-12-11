"""Measure lexical memory retrieval quality on labelled synthetic cases.

Origin: README Roadmap item 5 and docs/ARCHITECTURE.md (vector search only
after retrieval benchmarks justify it). This is the lexical baseline any
future vector/hybrid change must beat. Cases are synthetic and labelled by
construction; they measure the harness and the lexical ranker on easy
queries, not production retrieval quality.
"""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory

FACTS = [
    ("clamp", "clamp bounds a value to the inclusive low high range"),
    ("slug", "slugify makes a lowercase hyphen separated slug"),
    ("invoice", "invoice total sums item prices with tax"),
    ("daemon", "daemon guard waits when available memory is low"),
    ("patch", "patch proposal is verified in a disposable worktree"),
    ("oracle", "oracle benchmark compares providers under the same budget"),
    ("skill", "verified skill transfer is measured on unseen instances"),
    ("mold", "mold slot candidates only become proposals after tests pass"),
    ("ast", "ast index extracts symbols imports and call references"),
    ("ttl", "memory records expire after their ttl and can be purged"),
]
QUERIES = [
    ("clamp value range", ["clamp"]),
    ("lowercase slug hyphen", ["slug"]),
    ("invoice tax total", ["invoice"]),
    ("memory guard daemon", ["daemon", "ttl"]),
    ("verified patch worktree", ["patch"]),
    ("providers same budget benchmark", ["oracle"]),
    ("skill transfer unseen", ["skill"]),
    ("mold slot proposals tests", ["mold"]),
    ("symbols imports ast", ["ast"]),
    ("memory expire ttl purged", ["ttl"]),
]


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = {label: store.add("bench", content) for label, content in FACTS}

        def search(query: str, k: int) -> list[int]:
            return [
                record["id"]
                for record in retrieve_memories(store, query, scope="bench", limit=k)
            ]

        report = evaluate_retrieval(
            search,
            [
                {"query": query, "relevant": [ids[label] for label in labels]}
                for query, labels in QUERIES
            ],
            k=3,
        )
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "ranker": "lexical retrieve_memories (no embedder)",
        **report,
    }
    out = Path(__file__).with_name("results-2026-12-11.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"P@3={report['precision_at_k']} R@3={report['recall_at_k']} "
        f"MRR={report['mrr']} hit@3={report['hit_rate_at_k']} -> {out.name}"
    )


if __name__ == "__main__":
    main()
