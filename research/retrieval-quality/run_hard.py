"""Hard retrieval cases: morphological variants and synonym paraphrases.

Origin: research/retrieval-quality/README.md — future vector/hybrid changes
must beat the lexical baseline on harder cases (paraphrases without shared
tokens) before entering. Same 10-fact corpus as ``run.py``; queries split in
two subsets, labelled by construction:

- ``morphological``: query words are inflected variants of fact words
  (``expiring``/``expire``), so exact-token lexical matching mostly fails
  while character n-grams still share stems.
- ``synonym``: no query token appears in the relevant fact at all (checked
  and recorded per case); only real semantics could bridge these.

Candidates measured under the same protocol (k=3): lexical baseline and
hybrid with the deterministic CPU-only ``HashingEmbedder`` (no model, no
tokens, no GPU) at the default lexical weight. Synthetic and small: this
measures where string similarity stops, not production retrieval quality.
"""

from __future__ import annotations

import json
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.hash_embedder import HashingEmbedder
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
MORPHOLOGICAL = [
    ("clamping bounded values", ["clamp"]),
    ("slugified lowercased hyphenation", ["slug"]),
    ("invoicing totals taxation", ["invoice"]),
    ("guarding daemons waiting", ["daemon"]),
    ("verifying patches disposably", ["patch"]),
    ("comparing provider budgets", ["oracle"]),
    ("transferring skills unseenly", ["skill"]),
    ("proposing candidate testing", ["mold"]),
    ("extracting symbolic importing", ["ast"]),
    ("expiring record purging", ["ttl"]),
]
SYNONYM = [
    ("cap a number inside minimum maximum limits", ["clamp"]),
    ("url friendly title text", ["slug"]),
    ("bill amount including charges", ["invoice"]),
    ("background process pauses under ram pressure", ["daemon"]),
    ("change checked inside throwaway checkout", ["patch"]),
    ("contestants judged with identical allowance", ["oracle"]),
    ("ability carried to fresh examples", ["skill"]),
    ("fills turn into suggestions once checks succeed", ["mold"]),
    ("code structure catalogue of definitions", ["ast"]),
    ("stored notes removed once stale", ["ttl"]),
]
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _tokens(text: str) -> set[str]:
    return {t.casefold() for t in _TOKEN_RE.findall(text) if len(t) > 1}


def main() -> None:
    facts = dict(FACTS)
    subsets = {"morphological": MORPHOLOGICAL, "synonym": SYNONYM}
    shared = {
        name: {
            query: sorted(_tokens(query) & _tokens(facts[labels[0]]))
            for query, labels in queries
        }
        for name, queries in subsets.items()
    }
    embedder = HashingEmbedder()
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-hard-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = {label: store.add("bench", content) for label, content in FACTS}

        def lexical(query: str, k: int) -> list[int]:
            return [r["id"] for r in retrieve_memories(store, query, scope="bench", limit=k)]

        def hybrid(query: str, k: int) -> list[int]:
            return [
                r["id"]
                for r in retrieve_memories(
                    store, query, scope="bench", limit=k, embedder=embedder
                )
            ]

        results: dict[str, dict[str, object]] = {}
        for name, queries in subsets.items():
            cases = [
                {"query": query, "relevant": [ids[label] for label in labels]}
                for query, labels in queries
            ]
            results[name] = {
                "lexical": evaluate_retrieval(lexical, cases, k=3),
                "hybrid_hashing": evaluate_retrieval(hybrid, cases, k=3),
            }
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": "same 10-fact corpus as run.py, k=3, hybrid at default lexical_weight=0.65",
        "embedder": "HashingEmbedder(dimensions=512, ngram_range=(3,5), token_weight=2.0)",
        "shared_exact_tokens_with_relevant_fact": shared,
        "subsets": results,
        "limitations": [
            "Synthetic, labelled by construction, 10 queries per subset.",
            ("Hashing embedder is string similarity, not semantics; synonym "
             "paraphrases are expected to stay near chance."),
            ("Hybrid mode returns every candidate scored; precision@3 is "
             "capped by the single relevant fact per query."),
        ],
    }
    out = Path(__file__).with_name("results-hard-2026-12-11.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, result in results.items():
        for ranker, report in result.items():
            print(
                f"{name}/{ranker}: P@3={report['precision_at_k']} "
                f"R@3={report['recall_at_k']} MRR={report['mrr']} "
                f"hit@3={report['hit_rate_at_k']}"
            )
    print(f"-> {out.name}")


if __name__ == "__main__":
    main()
