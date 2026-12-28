"""Real local e5 semantic ranking for the workbench, fail-closed.

The model is ``intfloat/multilingual-e5-small`` run through ONNX on CPU,
exactly as measured in ``pesquisa-e5-rrf/`` (``query:``/``passage:``
prefixes, attention-mask mean pooling, L2 normalization). This module
NEVER downloads anything and never calls the network: it only uses a
model already on disk plus the optional ``retrieval`` extra
(onnxruntime + tokenizers + numpy). When either is missing the status
says so explicitly (``available: False`` with named reasons) and the
caller either degrades to honestly-labelled BM25-only or, in strict
mode, refuses to search. It never fabricates a semantic ranking.

Model lookup order: explicit ``model_dir``, ``$AURIX_E5_MODEL_DIR``,
``.aurix/models/multilingual-e5-small``, ``pesquisa-e5-rrf/model``.
Accepted layouts: ``<dir>/onnx/model_O4.onnx`` + ``onnx/tokenizer.json``
(the pesquisa layout) or flat ``<dir>/model_O4.onnx``/``model.onnx`` +
``tokenizer.json``.
"""
from __future__ import annotations

import importlib.util
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from aurix.knowledge import KnowledgeIndex
from aurix.workbench import HybridRetriever

MODEL_NAME = "intfloat/multilingual-e5-small"
ENV_MODEL_DIR = "AURIX_E5_MODEL_DIR"
DEFAULT_DIRS = (".aurix/models/multilingual-e5-small", "pesquisa-e5-rrf/model")
_MODEL_FILES = ("onnx/model_O4.onnx", "model_O4.onnx", "onnx/model.onnx",
                "model.onnx")
_TOKENIZER_FILES = ("onnx/tokenizer.json", "tokenizer.json")
_DEPS = ("onnxruntime", "tokenizers", "numpy")
# Bounded full-corpus semantic scan: beyond this many chunks the ranker
# says so in its status instead of silently pretending full coverage.
MAX_SEMANTIC_CHUNKS = 5000


class E5Unavailable(RuntimeError):
    """e5 was required (strict) but the local model/deps are absent."""

    def __init__(self, status: dict[str, Any]):
        self.status = status
        super().__init__(
            "e5 local indisponível (fail-closed): "
            + "; ".join(status.get("reasons", ["desconhecido"])))


def _find_files(base: Path) -> tuple[Path | None, Path | None]:
    model = next((base / rel for rel in _MODEL_FILES
                  if (base / rel).is_file()), None)
    tokenizer = next((base / rel for rel in _TOKENIZER_FILES
                      if (base / rel).is_file()), None)
    return model, tokenizer


def probe_e5(model_dir: str | Path | None = None) -> dict[str, Any]:
    """Report local e5 availability without loading or downloading."""
    candidates: list[Path] = []
    if model_dir:
        candidates.append(Path(model_dir).expanduser())
    elif os.environ.get(ENV_MODEL_DIR):
        candidates.append(Path(os.environ[ENV_MODEL_DIR]).expanduser())
    else:
        candidates.extend(Path(d) for d in DEFAULT_DIRS)
    missing_deps = [d for d in _DEPS if importlib.util.find_spec(d) is None]
    if "tokenizers" not in missing_deps:
        try:
            from tokenizers import Tokenizer
            if not hasattr(Tokenizer, "from_file"):
                missing_deps.append("tokenizers<0.23")
        except Exception:  # noqa: BLE001 - probe must fail closed
            missing_deps.append("tokenizers<0.23")
    reasons: list[str] = []
    found_dir = model = tokenizer = None
    for base in candidates:
        m, t = _find_files(base)
        if m is not None and t is not None:
            found_dir, model, tokenizer = base, m, t
            break
    if found_dir is None:
        reasons.append(
            "modelo e5 não encontrado localmente (procurado em: "
            + ", ".join(str(c) for c in candidates)
            + "); nenhum download é feito")
    if missing_deps:
        reasons.append("dependências opcionais ausentes: "
                       + ", ".join(missing_deps)
                       + " (extra 'retrieval')")
    return {
        "schema": "aurix.e5-status/v1",
        "model": MODEL_NAME,
        "available": found_dir is not None and not missing_deps,
        "model_dir": str(found_dir) if found_dir else None,
        "model_file": str(model) if model else None,
        "tokenizer_file": str(tokenizer) if tokenizer else None,
        "missing_deps": missing_deps,
        "reasons": reasons,
        "download": "never",
    }


class E5Embedder:
    """ONNX e5 embedder; construction is fail-closed via probe."""

    def __init__(self, model_dir: str | Path | None = None):
        self.status = probe_e5(model_dir)
        if not self.status["available"]:
            raise E5Unavailable(self.status)
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self._tokenizer = Tokenizer.from_file(self.status["tokenizer_file"])
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            self.status["model_file"], sess_options=options,
            providers=["CPUExecutionProvider"])
        self._input_names = {i.name for i in self._session.get_inputs()}

    def embed(self, texts: list[str], *, prefix: str) -> list[list[float]]:
        import numpy as np

        # Length-sorted batches cut padding waste on CPU; order restored.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        vectors: list[list[float]] = [[] for _ in texts]
        for start in range(0, len(order), 32):
            idxs = order[start:start + 32]
            batch = [prefix + texts[i] for i in idxs]
            encs = self._tokenizer.encode_batch(batch)
            width = min(512, max(len(e.ids) for e in encs))
            ids = np.zeros((len(encs), width), dtype=np.int64)
            mask = np.zeros_like(ids)
            for row, enc in enumerate(encs):
                take = min(len(enc.ids), 512)
                ids[row, :take] = enc.ids[:take]
                mask[row, :take] = enc.attention_mask[:take]
            feeds: dict[str, Any] = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = np.zeros_like(ids)
            hidden = self._session.run(None, feeds)[0]
            weights = mask[:, :, None].astype(np.float32)
            pooled = (hidden * weights).sum(1) / np.clip(
                weights.sum(1), 1, None)
            pooled = pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
            for idx, vector in zip(idxs, pooled.astype(np.float32).tolist(),
                                   strict=True):
                vectors[idx] = vector
        return vectors

    def embed_query(self, query: str) -> list[float]:
        return self.embed([query], prefix="query: ")[0]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self.embed(texts, prefix="passage: ")


def _cosine(a: list[float], b: list[float]) -> float:
    # Embeddings are L2-normalized, so the dot product is the cosine.
    return sum(x * y for x, y in zip(a, b, strict=False))


class E5SemanticRanker:
    """Callable for HybridRetriever: cosine rank over the whole index.

    Scans up to ``MAX_SEMANTIC_CHUNKS`` chunks (passage embeddings are
    cached by citation_id), so cross-language queries can surface hits
    BM25 missed -- the measured cross-lang e5-puro configuration. The
    scan bound is reported in ``status()``, never hidden.
    """

    def __init__(self, index: KnowledgeIndex, embedder: Any, *,
                 max_chunks: int = MAX_SEMANTIC_CHUNKS):
        self.index = index
        self.embedder = embedder
        self.max_chunks = max(1, int(max_chunks))
        self._cache: dict[str, list[float]] = {}
        self._scanned = 0
        self._truncated = False

    def status(self) -> dict[str, Any]:
        base = dict(getattr(self.embedder, "status", {}) or {})
        base.update({"available": True, "ranker": "e5-cosine",
                     "chunks_scanned": self._scanned,
                     "scan_truncated": self._truncated,
                     "max_chunks": self.max_chunks,
                     "cached_passages": len(self._cache)})
        return base

    def __call__(self, query: str, candidate_ids: Iterable[str],
                 limit: int) -> list[str]:
        chunks = self.index.all_chunks(limit=self.max_chunks + 1)
        self._truncated = len(chunks) > self.max_chunks
        chunks = chunks[:self.max_chunks]
        self._scanned = len(chunks)
        missing = [c for c in chunks
                   if c["citation_id"] not in self._cache]
        if missing:
            vectors = self.embedder.embed_passages(
                [c["content"] for c in missing])
            for chunk, vector in zip(missing, vectors, strict=True):
                self._cache[chunk["citation_id"]] = vector
        query_vector = self.embedder.embed_query(query)
        try:
            import numpy as np
            matrix = np.asarray(
                [self._cache[c["citation_id"]] for c in chunks],
                dtype=np.float32)
            scores = matrix @ np.asarray(query_vector, dtype=np.float32)
            order = sorted(range(len(chunks)),
                           key=lambda i: (-float(scores[i]),
                                          chunks[i]["citation_id"]))
            ranked = [chunks[i] for i in order]
        except ImportError:
            ranked = sorted(
                chunks,
                key=lambda c: (-_cosine(query_vector,
                                        self._cache[c["citation_id"]]),
                               c["citation_id"]))
        return [c["citation_id"] for c in ranked[:max(1, int(limit))]]


def build_retriever(index: KnowledgeIndex, *,
                    corpus_lang: str | None = None,
                    model_dir: str | Path | None = None,
                    strict_e5: bool = False) -> HybridRetriever:
    """Wire the workbench retriever with real e5 when locally present.

    Fail-closed: with ``strict_e5`` an absent model/deps raise
    ``E5Unavailable``; without it the retriever is BM25-only and every
    result carries the e5 status with the named reasons.
    """
    status = probe_e5(model_dir)
    if not status["available"]:
        if strict_e5:
            raise E5Unavailable(status)
        return HybridRetriever(index, corpus_lang=corpus_lang,
                               semantic_status=status)
    ranker = E5SemanticRanker(index, E5Embedder(model_dir))
    return HybridRetriever(index, semantic=ranker,
                           corpus_lang=corpus_lang,
                           semantic_status=ranker.status)
