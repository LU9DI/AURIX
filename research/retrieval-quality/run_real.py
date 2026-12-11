"""Real repo-derived retrieval cases (next step recorded in README.md here).

Origin: research/retrieval-quality/README.md — after the synthetic hard cases
and the min_score cutoff sweep, "casos derivados de memórias reais do próprio
repo, medidos contra estes números, antes de qualquer default mudar".

Protocol: the corpus is verbatim paragraphs extracted deterministically from
this repository's own README.md, docs/ARCHITECTURE.md and docs/SAFETY.md
(90-600 chars, no code fences/tables/headings, deduplicated, file order),
stored as memory records in that order. Each labelled case is a hand-written
recall query anchored to a unique verbatim phrase; the relevant record is the
one containing the anchor (asserted unique at runtime, so a doc edit that
removes/duplicates an anchor fails loudly instead of silently relabelling).
Configs measured at k=3: lexical and hybrid (HashingEmbedder) at
candidate_limit=100 (the historical backend cap) vs 500 (the documented
--memory-candidates maximum), plus hybrid min_score 0.15/0.21/0.30 at 500,
and the same 5 negative queries as run_cutoff.py.

Honest limits: queries are author-written against known facts (not sampled
from real user recall), one relevant record per query, and paragraphs are
longer/cleaner than typical memory records. This measures ranking and the
candidate-window truncation on real text; it is not production quality.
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

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ["README.md", "docs/ARCHITECTURE.md", "docs/SAFETY.md"]

# (anchor phrase verbatim in exactly one corpus paragraph, recall query)
CASES = [
    ("never auto-loads a `.env`",
     "planted env file in workspace must not grant execution authority"),
    ("defaults to **Ollama on your own computer**",
     "default local inference no hosted api key or paid tokens required"),
    ("Hosted compatible APIs are also possible, but are **opt-in**",
     "hosted apis opt in may cost money never silently switch provider"),
    ("As a *generator* it is weak",
     "generator weak greedy decoding reproduces next bytes repetition"),
    ("The autonomous benchmark asks the configured model",
     "autonomous benchmark known defect fixture disposable candidate pytest"),
    ("read a specific public page through its built-in HTTP research adapter",
     "read public page http research adapter explicit allowed hostnames"),
    ("The cache never stores tool-call responses",
     "cache never stores tool call responses memory only workspace fingerprint"),
    ("fixed `pytest`/`ruff` commands inside an operator-selected Docker image",
     "docker image network disabled read only root filesystem pytest ruff"),
    ("SQLite is the zero-setup default. Memory is opt-in",
     "sqlite zero setup memory opt in does not automatically persist prompts"),
    ("prepare a unified diff using the `propose_patch` tool",
     "prepare unified diff saved proposals manual review not apply automatically"),
    ("fails closed when a provider returns malformed JSON",
     "fails closed malformed json invalid response does not execute tool"),
    ("Memory search ranks recent records in the selected scope",
     "memory search ranks recent records deterministic lexical overlap"),
    ("separates persistent memory from a reviewable learning queue",
     "persistent memory reviewable learning queue candidates not automatically truth"),
    ("local SQLite knowledge index for text and source-code files",
     "local sqlite knowledge index source code lexical ranking traceability"),
    ("persistent local queue of study topics",
     "persistent local queue study topics bounded background study cycles"),
    ("call `review_proposal` after creating a proposal",
     "review proposal bounded heuristic scan added unified diff lines"),
    ("validates its immutable `sha256:` image ID",
     "docker proposal verification validates immutable sha256 image id"),
    ("writes a fsynced per-proposal journal before mutation",
     "patch application fsynced journal before mutation transaction recovery"),
    ("Store compact reusable facts and task outcomes",
     "store compact reusable facts provenance timestamp scope deletion"),
    ("Workspace tools enforce root-relative paths",
     "workspace tools root relative paths reject symlink cap result sizes"),
    ("does not automatically edit files or execute model-proposed commands",
     "agent does not automatically edit files execute model proposed commands"),
]
NEGATIVE = [
    "quantum chromodynamics lattice gauge",
    "sourdough bread baking recipe oven",
    "photosynthesis chlorophyll sunlight leaves",
    "stock market dividend portfolio bonds",
    "volcano eruption magma tectonic plates",
]


def corpus() -> list[tuple[str, str]]:
    records: list[tuple[str, str]] = []
    seen: set[str] = set()
    for source in SOURCES:
        text = (ROOT / source).read_text(encoding="utf-8")
        for paragraph in re.split(r"\n\s*\n", text):
            cleaned = " ".join(paragraph.split())
            if (
                90 <= len(cleaned) <= 600
                and "```" not in cleaned
                and not cleaned.startswith(("#", "|"))
                and cleaned not in seen
            ):
                seen.add(cleaned)
                records.append((source, cleaned))
    return records


def main() -> None:
    records = corpus()
    embedder = HashingEmbedder()
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-real-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = [store.add("bench", content) for _, content in records]
        cases = []
        for anchor, query in CASES:
            hits = [ids[i] for i, (_, c) in enumerate(records) if anchor in c]
            if len(hits) != 1:
                raise SystemExit(f"anchor {anchor!r}: {len(hits)} corpus hits, want 1")
            cases.append({"query": query, "relevant": hits, "anchor": anchor})

        def make_search(*, hybrid: bool, candidates: int, min_score: float = 0.0):
            def search(query: str, k: int) -> list[int]:
                return [
                    r["id"]
                    for r in retrieve_memories(
                        store,
                        query,
                        scope="bench",
                        limit=k,
                        candidate_limit=candidates,
                        embedder=embedder if hybrid else None,
                        min_score=min_score,
                    )
                ]

            return search

        configs = {
            "lexical_candidates100": make_search(hybrid=False, candidates=100),
            "lexical_candidates500": make_search(hybrid=False, candidates=500),
            "hybrid_candidates100": make_search(hybrid=True, candidates=100),
            "hybrid_candidates500": make_search(hybrid=True, candidates=500),
            "hybrid_candidates500_min0.15": make_search(
                hybrid=True, candidates=500, min_score=0.15
            ),
            "hybrid_candidates500_min0.21": make_search(
                hybrid=True, candidates=500, min_score=0.21
            ),
            "hybrid_candidates500_min0.30": make_search(
                hybrid=True, candidates=500, min_score=0.30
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
                f"hit@3={entry['hit_rate_at_k']} "
                f"negative_fp={sum(returned)}/15"
            )
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim paragraphs from {SOURCES} as memory "
            f"records in file order, {len(cases)} anchored recall queries, "
            "k=3, lexical vs hybrid HashingEmbedder, candidate_limit 100 vs "
            "500, hybrid min_score sweep, 5 negative queries"
        ),
        "corpus_records": len(records),
        "cases": [
            {"query": c["query"], "anchor": c["anchor"]} for c in cases
        ],
        "negative_queries": NEGATIVE,
        "results": results,
        "limitations": [
            (
                "Queries author-written against known facts; one relevant "
                "record per query; not sampled user recall."
            ),
            "Doc paragraphs are longer/cleaner than typical memory records.",
            (
                "candidate_limit=100 sees only the 100 most recent records, so "
                "early-README anchors are unreachable there by construction; "
                "that truncation is part of what is measured."
            ),
        ],
    }
    out = Path(__file__).with_name("results-real-2026-12-11.json")
    out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"corpus={len(records)} cases={len(cases)} -> {out.name}")


if __name__ == "__main__":
    main()
