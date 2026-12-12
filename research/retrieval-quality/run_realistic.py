"""Realistic recall queries on the real repo corpus.

Origin: research/retrieval-quality/README.md, recorded next step after the
chunking measurement: "queries de recall mais realistas (menos adversariais
que sinonimo-forcado) ... antes de qualquer default mudar".

Protocol: identical corpus and 21 anchors as run_real.py / run_static.py
(verbatim paragraphs, k=3, candidate_limit=500, same pinned static model
supplied by the operator, SHA-256 recorded), but each query is phrased the
way a user actually recalls a fact -- a natural question with partial,
incidental token overlap -- instead of keyword-stuffed (run_real.py, R@3
1.0) or zero-shared-token synonym-forced (run_real_paraphrase.py, lexical
0/21, static 9/21). Shared-token overlap per query is measured and
reported so the regime is characterized, not assumed. Configs: lexical,
hashing hybrid 0.65 (control), static hybrid 0.65/0.35/0.15/0.05, static
0.05 and 0.35 with min_score 0.30/0.40, plus 5 realistic off-topic
negative queries. No parameter was tuned on these queries; weights/cutoffs
are the previously recorded grid, so this is a held-out query set for them.

Honest limits: queries author-written against known facts, one relevant
record per query, English only (the corpus language; PT queries against EN
records are the separate multilingual step). Not sampled user recall.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from run_real import CASES, corpus

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.hash_embedder import HashingEmbedder
from aurix.memory.retrieval import _tokens, retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder

# anchor -> natural recall question, partial incidental overlap by design
QUERIES = {
    "never auto-loads a `.env`":
        "can a file in the project folder give the agent permission to run commands?",
    "defaults to **Ollama on your own computer**":
        "do I need to pay for an API key to use it, or does it run on my machine?",
    "Hosted compatible APIs are also possible, but are **opt-in**":
        "what happens if I want to use a cloud model instead of the local one?",
    "As a *generator* it is weak":
        "why does the local model repeat itself when it writes code?",
    "The autonomous benchmark asks the configured model":
        "how does it test itself on a broken project?",
    "read a specific public page through its built-in HTTP research adapter":
        "can it open a web page for me, and what do I need to allow first?",
    "The cache never stores tool-call responses":
        "what does the cache keep, and what does it refuse to store?",
    "fixed `pytest`/`ruff` commands inside an operator-selected Docker image":
        "how are tests run without network access?",
    "SQLite is the zero-setup default. Memory is opt-in":
        "does it remember my prompts automatically?",
    "prepare a unified diff using the `propose_patch` tool":
        "when it suggests a code change, does it apply it right away?",
    "fails closed when a provider returns malformed JSON":
        "what if the model answers with broken JSON?",
    "Memory search ranks recent records in the selected scope":
        "how does memory search decide which records come first?",
    "separates persistent memory from a reviewable learning queue":
        "do suggested lessons become facts on their own?",
    "local SQLite knowledge index for text and source-code files":
        "can it index my codebase so I can search it offline?",
    "persistent local queue of study topics":
        "where do the topics it studies on its own get kept?",
    "call `review_proposal` after creating a proposal":
        "what should I check before approving a suggested change?",
    "validates its immutable `sha256:` image ID":
        "how do I know the Docker image is the exact one I approved?",
    "writes a fsynced per-proposal journal before mutation":
        "what happens if it crashes in the middle of applying a patch?",
    "Store compact reusable facts and task outcomes":
        "what kind of things should I save to memory?",
    "Workspace tools enforce root-relative paths":
        "can the tools read files outside the project folder?",
    "does not automatically edit files or execute model-proposed commands":
        "will it edit my files or run commands without asking me?",
}
NEGATIVE = [
    "what is the weather forecast for tomorrow?",
    "how do I bake sourdough bread at home?",
    "who won the football match last night?",
    "best way to invest in dividend stocks",
    "how tall is Mount Everest?",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model-dir", default=os.environ.get("AURIX_STATIC_MODEL_DIR")
    )
    args = parser.parse_args()
    if not args.model_dir:
        raise SystemExit(
            "pass --model-dir or set AURIX_STATIC_MODEL_DIR (no download)"
        )
    model_dir = Path(args.model_dir)
    static = StaticEmbedder(model_dir)
    records = corpus()
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-realistic-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = [store.add("bench", content) for _, content in records]
        cases, overlap = [], []
        for anchor, _ in CASES:
            hits = [i for i, (_, c) in enumerate(records) if anchor in c]
            if len(hits) != 1:
                raise SystemExit(f"anchor {anchor!r}: {len(hits)} hits, want 1")
            query = QUERIES[anchor]
            q_tokens = set(_tokens(query))
            shared = q_tokens & set(_tokens(records[hits[0]][1]))
            overlap.append({
                "anchor": anchor, "query": query,
                "query_tokens": len(q_tokens), "shared_tokens": len(shared),
                "shared_fraction": round(len(shared) / max(len(q_tokens), 1), 3),
            })
            cases.append({"query": query, "relevant": [ids[hits[0]]],
                          "anchor": anchor})

        def make_search(embedder=None, weight=0.65, min_score=0.0):
            def search(query: str, k: int) -> list[int]:
                return [
                    r["id"]
                    for r in retrieve_memories(
                        store, query, scope="bench", limit=k,
                        candidate_limit=500, embedder=embedder,
                        lexical_weight=weight, min_score=min_score,
                    )
                ]
            return search

        configs = {
            "lexical": make_search(),
            "hashing_weight0.65": make_search(HashingEmbedder()),
            "static_weight0.65": make_search(static),
            "static_weight0.35": make_search(static, weight=0.35),
            "static_weight0.15": make_search(static, weight=0.15),
            "static_weight0.05": make_search(static, weight=0.05),
            "static_weight0.05_min0.30": make_search(
                static, weight=0.05, min_score=0.30),
            "static_weight0.05_min0.40": make_search(
                static, weight=0.05, min_score=0.40),
            "static_weight0.35_min0.30": make_search(
                static, weight=0.35, min_score=0.30),
            "static_weight0.35_min0.40": make_search(
                static, weight=0.35, min_score=0.40),
        }
        results: dict[str, object] = {}
        for name, search in configs.items():
            entry = evaluate_retrieval(search, cases, k=3)
            returned = [len(search(q, 3)) for q in NEGATIVE]
            entry["negative"] = {
                "queries": len(NEGATIVE),
                "returned_per_query": returned,
                "false_positives_total": sum(returned),
            }
            results[name] = entry
            print(f"{name}: R@3={entry['recall_at_k']} MRR={entry['mrr']} "
                  f"hit@3={entry['hit_rate_at_k']} "
                  f"negative_fp={sum(returned)}/15")
    fractions = [o["shared_fraction"] for o in overlap]
    print(f"shared-token fraction: mean={statistics.mean(fractions):.3f} "
          f"median={statistics.median(fractions):.3f} "
          f"min={min(fractions)} max={max(fractions)}")
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim paragraphs, {len(cases)} realistic "
            "natural-question recall queries on the same 21 anchors, k=3, "
            "candidate_limit=500, lexical vs hashing vs static hybrid on "
            "the previously recorded weight/min_score grid (held-out query "
            "set, no tuning on these queries), 5 realistic negatives"
        ),
        "corpus_records": len(records),
        "model_files": {
            name: {"sha256": _sha256(model_dir / name),
                   "bytes": (model_dir / name).stat().st_size}
            for name in ("model.safetensors", "tokenizer.json")
        },
        "shared_token_overlap": overlap,
        "negative_queries": NEGATIVE,
        "results": results,
        "limitations": [
            ("Queries author-written against known facts; one relevant "
             "record per query; not sampled user recall."),
            ("English only; PT queries against EN records are the separate "
             "multilingual step."),
            "Doc paragraphs are longer/cleaner than typical memory records.",
        ],
    }
    out = Path(__file__).with_name("results-realistic-2026-12-12.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"corpus={len(records)} cases={len(cases)} -> {out.name}")


if __name__ == "__main__":
    main()
