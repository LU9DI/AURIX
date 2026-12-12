"""Realistic PT recall queries against the EN corpus (multilingual step).

Origin: research/retrieval-quality/README.md -- the realistic-queries round
(2026-12-12) recorded PT queries against EN records as the separate
multilingual step, and the user operates in Portuguese while the records are
English. Protocol identical to run_realistic.py (same 131-paragraph corpus,
same 21 anchors, k=3, candidate_limit=500, same pinned static model, same
previously recorded weight/min_score grid, 5 negatives), with each query a
natural Portuguese translation of the EN realistic question, written before
measuring and not tuned afterwards. Shared-token overlap is measured the
same way; cognates and technical terms (JSON, Docker, cache) are the only
expected overlap. No parameter was tuned on these queries.

Honest limits: translations are author-written, one relevant record per
query, PT only; this measures the cross-lingual gap of the current pinned
(English) static model and lexical path, not a multilingual model.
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

# anchor -> natural PT recall question (translation of run_realistic.py,
# declared before measuring)
QUERIES = {'never auto-loads a `.env`': 'um arquivo na pasta do projeto pode dar '
                              'permissão para o agente executar comandos?',
 'defaults to **Ollama on your own computer**': 'preciso pagar por uma chave '
                                                'de API para usar, ou roda na '
                                                'minha máquina?',
 'Hosted compatible APIs are also possible, but are **opt-in**': 'o que '
                                                                 'acontece se '
                                                                 'eu quiser '
                                                                 'usar um '
                                                                 'modelo na '
                                                                 'nuvem em '
                                                                 'vez do '
                                                                 'local?',
 'As a *generator* it is weak': 'por que o modelo local se repete quando '
                                'escreve código?',
 'The autonomous benchmark asks the configured model': 'como ele se testa em '
                                                       'um projeto quebrado?',
 'read a specific public page through its built-in HTTP research adapter': 'ele '
                                                                           'consegue '
                                                                           'abrir '
                                                                           'uma '
                                                                           'página '
                                                                           'da '
                                                                           'web '
                                                                           'para '
                                                                           'mim, '
                                                                           'e '
                                                                           'o '
                                                                           'que '
                                                                           'preciso '
                                                                           'permitir '
                                                                           'antes?',
 'The cache never stores tool-call responses': 'o que o cache guarda, e o que '
                                               'ele se recusa a guardar?',
 'fixed `pytest`/`ruff` commands inside an operator-selected Docker image': 'como '
                                                                            'os '
                                                                            'testes '
                                                                            'rodam '
                                                                            'sem '
                                                                            'acesso '
                                                                            'à '
                                                                            'rede?',
 'SQLite is the zero-setup default. Memory is opt-in': 'ele lembra dos meus '
                                                       'comandos '
                                                       'automaticamente?',
 'prepare a unified diff using the `propose_patch` tool': 'quando ele sugere '
                                                          'uma mudança de '
                                                          'código, aplica na '
                                                          'hora?',
 'fails closed when a provider returns malformed JSON': 'e se o modelo '
                                                        'responder com JSON '
                                                        'quebrado?',
 'Memory search ranks recent records in the selected scope': 'como a busca na '
                                                             'memória decide '
                                                             'quais registros '
                                                             'vêm primeiro?',
 'separates persistent memory from a reviewable learning queue': 'lições '
                                                                 'sugeridas '
                                                                 'viram fatos '
                                                                 'sozinhas?',
 'local SQLite knowledge index for text and source-code files': 'ele consegue '
                                                                'indexar meu '
                                                                'código para '
                                                                'eu buscar '
                                                                'offline?',
 'persistent local queue of study topics': 'onde ficam guardados os temas que '
                                           'ele estuda sozinho?',
 'call `review_proposal` after creating a proposal': 'o que devo conferir '
                                                     'antes de aprovar uma '
                                                     'mudança sugerida?',
 'validates its immutable `sha256:` image ID': 'como sei que a imagem Docker '
                                               'é exatamente a que aprovei?',
 'writes a fsynced per-proposal journal before mutation': 'o que acontece se '
                                                          'ele travar no meio '
                                                          'da aplicação de um '
                                                          'patch?',
 'Store compact reusable facts and task outcomes': 'que tipo de coisa devo '
                                                   'salvar na memória?',
 'Workspace tools enforce root-relative paths': 'as ferramentas conseguem ler '
                                                'arquivos fora da pasta do '
                                                'projeto?',
 'does not automatically edit files or execute model-proposed commands': 'ele '
                                                                         'vai '
                                                                         'editar '
                                                                         'meus '
                                                                         'arquivos '
                                                                         'ou '
                                                                         'executar '
                                                                         'comandos '
                                                                         'sem '
                                                                         'me '
                                                                         'perguntar?'}
NEGATIVE = ['qual é a previsão do tempo para amanhã?',
 'como faço pão de fermentação natural em casa?',
 'quem ganhou o jogo de futebol ontem à noite?',
 'melhor forma de investir em ações que pagam dividendos',
 'qual é a altura do monte Everest?']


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
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-realistic-pt-") as tmp:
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
            f"{len(records)} verbatim EN paragraphs, {len(cases)} realistic "
            "PT natural-question recall queries on the same 21 anchors, k=3, "
            "candidate_limit=500, lexical vs hashing vs static hybrid on "
            "the previously recorded weight/min_score grid (held-out query "
            "set, no tuning on these queries), 5 realistic PT negatives"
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
            ("PT translations author-written before measuring; measures "
             "the cross-lingual gap of the pinned English static model, "
             "not a multilingual model."),
            "Doc paragraphs are longer/cleaner than typical memory records.",
        ],
    }
    out = Path(__file__).with_name("results-realistic-pt-2026-12-12.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"corpus={len(records)} cases={len(cases)} -> {out.name}")


if __name__ == "__main__":
    main()
