"""Zero-shared-token paraphrase queries on the real repo corpus.

Origin: research/retrieval-quality/README.md, final recorded next step after
the real-corpus measurement (R@3/MRR 1.0 with shared tokens): "queries sem
tokens compartilhados sobre este mesmo corpus real (o regime onde o lexical
e cego e o hashing so resolve morfologia), antes de qualquer default mudar".

Protocol: identical corpus and anchors as run_real.py (129 verbatim
paragraphs, 21 anchored records, k=3, candidate_limit=500), but each query
is a paraphrase sharing ZERO exact tokens with its relevant paragraph
(asserted at runtime with the production tokenizer, so a doc edit that
introduces a shared token fails loudly). Configs: lexical, hybrid
HashingEmbedder at lexical_weight 0.65 (default) / 0.35 / 0.15, and hybrid
default weight with min_score=0.21 (the synthetic-calibrated cutoff), plus
the same 5 negative queries.

Honest limits: queries author-written against known facts, one relevant
record per query; paraphrases mix synonyms and morphological variants, so
hits may come from character n-gram accidents, not semantics. This measures
the blind regime; it is not production quality and justifies no default
change by itself.
"""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from run_real import CASES, NEGATIVE, corpus

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.hash_embedder import HashingEmbedder
from aurix.memory.retrieval import _tokens, retrieve_memories
from aurix.memory.sqlite import SQLiteMemory

# anchor -> paraphrase query with zero exact tokens in the relevant paragraph
PARAPHRASES = {
    "never auto-loads a `.env`":
        "sneaky dotenv conferring runtime privileges",
    "defaults to **Ollama on your own computer**":
        "computation occurs domestically avoiding subscription billing",
    "Hosted compatible APIs are also possible, but are **opt-in**":
        "remote vendor endpoints need explicit consent plus payment",
    "As a *generator* it is weak":
        "deterministic continuation largely incorrect looping untrustworthy",
    "The autonomous benchmark asks the configured model":
        "deliberately broken sample repaired throwaway duplicate checked",
    "read a specific public page through its built-in HTTP research adapter":
        "fetching particular webpage requires preapproved domain list",
    "The cache never stores tool-call responses":
        "memoization excludes invocation outputs fingerprinted project identity",
    "fixed `pytest`/`ruff` commands inside an operator-selected Docker image":
        "sandboxed suites networking severed preinstalled environment fetching forbidden",
    "SQLite is the zero-setup default. Memory is opt-in":
        "embedded datastore initially remembering needs deliberate enabling requests unstored",
    "prepare a unified diff using the `propose_patch` tool":
        "drafted change stored awaiting human scrutiny unapplied",
    "fails closed when a provider returns malformed JSON":
        "garbled vendor reply rejected shutting safely nothing executes",
    "Memory search ranks recent records in the selected scope":
        "recall ordering newest entries chosen namespace vocabulary matching",
    "separates persistent memory from a reviewable learning queue":
        "suggested lessons await approval before becoming trusted facts",
    "local SQLite knowledge index for text and source-code files":
        "offline catalog codebase chunks keyword ordering provenance",
    "persistent local queue of study topics":
        "offline curiosity subjects queued unchecked annotations approval",
    "call `review_proposal` after creating a proposal":
        "approximate examination inserted change rows danger observations caveats",
    "validates its immutable `sha256:` image ID":
        "sandbox checking pinned unchangeable checksum identifier retaggable label",
    "writes a fsynced per-proposal journal before mutation":
        "interruption journaling synced preceding alteration halted prevents retrying",
    "Store compact reusable facts and task outcomes":
        "retain concise repeatable knowledge results origin timing namespace erasure",
    "Workspace tools enforce root-relative paths":
        "utilities anchored locations refusing linked entries limiting magnitude",
    "does not automatically edit files or execute model-proposed commands":
        "never modifies documents nor runs suggested instructions autonomously",
}


def main() -> None:
    records = corpus()
    anchors = [anchor for anchor, _ in CASES]
    if set(PARAPHRASES) != set(anchors):
        raise SystemExit("paraphrase anchors diverge from run_real.CASES")
    embedder = HashingEmbedder()
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-paraphrase-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = [store.add("bench", content) for _, content in records]
        cases = []
        for anchor in anchors:
            hits = [i for i, (_, c) in enumerate(records) if anchor in c]
            if len(hits) != 1:
                raise SystemExit(f"anchor {anchor!r}: {len(hits)} corpus hits, want 1")
            query = PARAPHRASES[anchor]
            shared = set(_tokens(query)) & set(_tokens(records[hits[0]][1]))
            if shared:
                raise SystemExit(f"anchor {anchor!r}: shared tokens {sorted(shared)}")
            cases.append({"query": query, "relevant": [ids[hits[0]]], "anchor": anchor})

        def make_search(*, hybrid: bool, weight: float = 0.65, min_score: float = 0.0):
            def search(query: str, k: int) -> list[int]:
                return [
                    r["id"]
                    for r in retrieve_memories(
                        store,
                        query,
                        scope="bench",
                        limit=k,
                        candidate_limit=500,
                        embedder=embedder if hybrid else None,
                        lexical_weight=weight,
                        min_score=min_score,
                    )
                ]

            return search

        configs = {
            "lexical_candidates500": make_search(hybrid=False),
            "hybrid_weight0.65": make_search(hybrid=True),
            "hybrid_weight0.35": make_search(hybrid=True, weight=0.35),
            "hybrid_weight0.15": make_search(hybrid=True, weight=0.15),
            "hybrid_weight0.65_min0.21": make_search(hybrid=True, min_score=0.21),
            "hybrid_weight0.15_min0.21": make_search(
                hybrid=True, weight=0.15, min_score=0.21
            ),
        }
        results: dict[str, object] = {}
        for name, search in configs.items():
            entry = evaluate_retrieval(search, cases, k=3)
            returned = [len(search(query, 3)) for query in NEGATIVE]
            entry["negative"] = {
                "queries": len(NEGATIVE),
                "returned_per_query": returned,
                "false_positives_total": sum(returned),
            }
            results[name] = entry
            print(
                f"{name}: R@3={entry['recall_at_k']} MRR={entry['mrr']} "
                f"hit@3={entry['hit_rate_at_k']} negative_fp={sum(returned)}/15"
            )
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim paragraphs (same corpus as run_real.py), "
            f"{len(cases)} paraphrase queries with zero exact tokens shared "
            "with the relevant paragraph (asserted), k=3, candidate_limit=500, "
            "lexical vs hybrid HashingEmbedder lexical_weight sweep and "
            "min_score=0.21, 5 negative queries"
        ),
        "corpus_records": len(records),
        "cases": [{"query": c["query"], "anchor": c["anchor"]} for c in cases],
        "negative_queries": NEGATIVE,
        "results": results,
        "limitations": [
            "Queries author-written against known facts; one relevant record per query.",
            (
                "Paraphrases mix synonyms and morphological variants; hits may be "
                "character n-gram accidents, not semantics."
            ),
            (
                "Zero shared tokens is stricter than typical user recall; this is "
                "the blind-regime bound, not production quality."
            ),
        ],
    }
    out = Path(__file__).with_name("results-real-paraphrase-2026-12-11.json")
    out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"corpus={len(records)} cases={len(cases)} -> {out.name}")


if __name__ == "__main__":
    main()
