"""Held-out PT queries for PT->EN expansion (next step recorded in README.md).

The 2026-12-12 expansion round measured 15/21, but the dictionary author had
seen those 21 queries, so it was not a held-out estimate. This round freezes
15 NEW realistic PT questions anchored to corpus paragraphs that were NOT
among the 21 labelled cases, written before running anything and before
re-reading aurix/memory/pt_en.py. Pre-registered rules: the dictionary is
NOT edited after seeing these results, weights/cutoffs are the recorded grid,
and no default changes in this round regardless of outcome -- this only
measures generalization of the mechanism to unseen phrasing/topics.

Same protocol otherwise: 131-paragraph EN corpus, k=3, candidate_limit=500,
same pinned static model (operator-supplied, no download), 5 new PT
negatives with no relevant record.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from run_real import corpus

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder

# (anchor phrase verbatim in exactly one corpus paragraph, PT recall query)
CASES = [
    ("inspect software projects, plan changes",
     "o que esse agente consegue fazer num projeto de software?"),
    ("Smaller quantized models may run on modest hardware",
     "modelo menor roda em computador modesto, perde capacidade?"),
    ("read-only environment checks",
     "como confiro se o ambiente está ok sem gastar nada?"),
    ("preserving the task header and most recent evidence",
     "quando a conversa fica grande demais, o que ele preserva?"),
    ("without putting the entire source into a single model prompt",
     "ele resume documento grande sem mandar tudo de uma vez pro modelo?"),
    ("map project ecosystems, manifests, test-file locations",
     "antes de propor mudança ele mapeia o que do projeto?"),
    ("dynamic code execution, subprocess/shell use",
     "o scanner de segurança procura quais padrões perigosos?"),
    ("Prompts and completions are not written to this file",
     "a telemetria guarda meus prompts e respostas?"),
    ("model-provided arguments are never executed",
     "quais comandos de teste ele pode rodar, posso passar argumentos?"),
    ("Do not share a database across mutually untrusted users",
     "posso compartilhar o banco de memória com usuários que não confio?"),
    ("independently request peer reviews",
     "ele consegue pedir opinião de outras IAs durante a tarefa?"),
    ("observes a stop file",
     "como paro o daemon de estudo autônomo?"),
    ("does **not** collect or recycle browser session cookies",
     "ele reutiliza cookies do navegador pra passar de login?"),
    ("they are not separate model weights",
     "os perfis de especialista são modelos separados?"),
    ("Token count is only one metric",
     "além de tokens, o que mais entra na avaliação das tarefas?"),
]

NEGATIVE = [
    "qual a receita de bolo de cenoura com cobertura?",
    "vai chover amanhã na minha cidade?",
    "quanto custa a passagem de avião para Lisboa?",
    "qual foi o resultado do jogo de futebol ontem?",
    "como plantar tomate em vaso pequeno?",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", default=os.environ.get("AURIX_STATIC_MODEL_DIR"))
    args = parser.parse_args()
    if not args.model_dir:
        raise SystemExit("pass --model-dir or set AURIX_STATIC_MODEL_DIR (no download)")
    model_dir = Path(args.model_dir)
    static = StaticEmbedder(model_dir)
    records = corpus()
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-pt-heldout-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = [store.add("bench", content) for _, content in records]
        cases = []
        for anchor, query in CASES:
            hits = [i for i, (_, c) in enumerate(records) if anchor in c]
            if len(hits) != 1:
                raise SystemExit(f"anchor {anchor!r}: {len(hits)} hits, want 1")
            cases.append({"query": query, "relevant": [ids[hits[0]]],
                          "anchor": anchor})

        def make_search(embedder=None, weight=0.65, expand=False):
            def search(query: str, k: int) -> list[int]:
                return [r["id"] for r in retrieve_memories(
                    store, query, scope="bench", limit=k, candidate_limit=500,
                    embedder=embedder, lexical_weight=weight,
                    pt_en_expansion=expand)]
            return search

        configs = {
            "lexical": make_search(),
            "lexical_pt_en": make_search(expand=True),
            "static_weight0.65": make_search(static),
            "static_weight0.65_pt_en": make_search(static, expand=True),
            "static_weight0.35_pt_en": make_search(static, weight=0.35, expand=True),
            "static_weight0.15_pt_en": make_search(static, weight=0.15, expand=True),
        }
        results: dict[str, object] = {}
        for name, search in configs.items():
            entry = evaluate_retrieval(search, cases, k=3)
            returned = [len(search(q, 3)) for q in NEGATIVE]
            entry["negative"] = {"queries": len(NEGATIVE),
                                 "returned_per_query": returned,
                                 "false_positives_total": sum(returned)}
            results[name] = entry
            print(f"{name}: R@3={entry['recall_at_k']} MRR={entry['mrr']} "
                  f"hit@3={entry['hit_rate_at_k']} negative_fp={sum(returned)}/15")
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim EN paragraphs, {len(cases)} NEW held-out "
            "realistic PT queries anchored to paragraphs outside the previous "
            "21 cases, frozen before measuring, dictionary not edited after, "
            "k=3, candidate_limit=500, recorded static weight grid, "
            "5 new PT negatives"
        ),
        "corpus_records": len(records),
        "model_files": {
            name: {"sha256": _sha256(model_dir / name),
                   "bytes": (model_dir / name).stat().st_size}
            for name in ("model.safetensors", "tokenizer.json")
        },
        "cases": [{"anchor": a, "query": q} for a, q in CASES],
        "negative_queries": NEGATIVE,
        "results": results,
        "limitations": [
            "Held-out w.r.t. dictionary authoring and previous queries, but "
            "still author-written against known facts; one relevant per query.",
            "15 cases only; small-sample noise is large.",
            "Doc paragraphs are longer/cleaner than typical memory records.",
        ],
    }
    out = Path(__file__).with_name("results-realistic-pt-heldout-2026-12-12.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"corpus={len(records)} cases={len(cases)} -> {out.name}")


if __name__ == "__main__":
    main()
