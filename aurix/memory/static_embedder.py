"""Static-embedding (Model2Vec-style) embedder, pure stdlib, CPU only.

Origin: research/retrieval-quality/README.md — zero-shared-token paraphrases
on the real repo corpus measured hybrid hashing at 1/21, and the recorded
next candidate was a static embedding table (Model2Vec: a sentence
transformer distilled offline into one vector per token; runtime is lookup
plus mean pooling, no neural forward pass, no tokens/GPU, no network).

This loader implements exactly that runtime behind the existing
``TextEmbedder`` protocol, with no new dependency: it reads a local model
directory containing ``model.safetensors`` (one ``embeddings`` tensor,
F32/F16/BF16) and ``tokenizer.json`` (BERT WordPiece vocab, as published by
MinishLab potion models). Nothing is downloaded here and no model weights
ship with AURIX: the operator supplies the directory, so provenance,
licence and size of the teacher-derived table stay an explicit, recorded
choice (see research/retrieval-quality/run_static.py, which hashes the
files it measures). Whether it earns a default is a benchmark question
against the recorded numbers (1/21 blind, 21/21 shared-token), not assumed.

Tokenisation mirrors the published BERT pipeline (lowercase, accent
stripping, punctuation split, greedy longest-match WordPiece with ``##``
continuations, unknown words to ``[UNK]``) closely enough for mean pooling;
it is not a general tokenizer library and special tokens are not added,
matching Model2Vec's encode path.
"""

from __future__ import annotations

import json
import math
import struct
import unicodedata
from array import array
from pathlib import Path

_MAX_CHARS = 20_000
_MAX_WORD_CHARS = 100
_MAX_HEADER_BYTES = 1_000_000
_MAX_MODEL_BYTES = 512 * 1024 * 1024
_DTYPES = {"F32": ("f", 4), "F16": ("e", 2), "BF16": (None, 2)}


def _strict_json(raw: str | bytes):
    def hook(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"duplicate JSON key: {k}")
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=hook)


def _is_punctuation(char: str) -> bool:
    return unicodedata.category(char).startswith("P") or char in "$+<=>^`|~"


class StaticEmbedder:
    """Mean-pooled static token embeddings loaded from a local directory."""

    def __init__(self, model_dir: str | Path, *, cache_size: int = 1024) -> None:
        if isinstance(cache_size, bool) or not isinstance(cache_size, int) or cache_size < 0:
            raise ValueError("cache_size must be a non-negative integer")
        self._cache_size = cache_size
        self._cache: dict[str, tuple[float, ...]] = {}
        directory = Path(model_dir)
        weights_path = directory / "model.safetensors"
        tokenizer_path = directory / "tokenizer.json"
        for path in (weights_path, tokenizer_path):
            if not path.is_file():
                raise FileNotFoundError(f"static model file not found: {path}")
        self._vocab = self._load_vocab(tokenizer_path)
        self._matrix, self.dimensions = self._load_matrix(weights_path)
        rows = len(self._matrix) // self.dimensions
        if rows != len(self._vocab):
            raise ValueError(
                f"embedding rows ({rows}) do not match tokenizer vocab ({len(self._vocab)})"
            )
        self._unk_id = self._vocab.get("[UNK]")

    @staticmethod
    def _load_vocab(path: Path) -> dict[str, int]:
        try:
            payload = _strict_json(path.read_text(encoding="utf-8"))
            vocab = payload["model"]["vocab"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"unreadable tokenizer.json: {path}") from exc
        if not isinstance(vocab, dict) or not vocab:
            raise ValueError("tokenizer vocab must be a non-empty object")
        result: dict[str, int] = {}
        for token, index in vocab.items():
            if not isinstance(token, str) or isinstance(index, bool) or not isinstance(index, int):
                raise ValueError("tokenizer vocab must map strings to integer ids")
            result[token] = index
        if sorted(result.values()) != list(range(len(result))):
            raise ValueError("tokenizer vocab ids must be contiguous from 0")
        return result

    @staticmethod
    def _load_matrix(path: Path) -> tuple[array, int]:
        size = path.stat().st_size
        if size > _MAX_MODEL_BYTES:
            raise ValueError(f"model.safetensors exceeds {_MAX_MODEL_BYTES} bytes")
        raw = path.read_bytes()
        if len(raw) < 8:
            raise ValueError("model.safetensors is truncated")
        (header_len,) = struct.unpack("<Q", raw[:8])
        if not 0 < header_len <= _MAX_HEADER_BYTES or 8 + header_len > len(raw):
            raise ValueError("model.safetensors header length is invalid")
        try:
            header = _strict_json(raw[8 : 8 + header_len])
            spec = header["embeddings"]
            dtype, shape, offsets = spec["dtype"], spec["shape"], spec["data_offsets"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("model.safetensors has no readable 'embeddings' tensor") from exc
        if dtype not in _DTYPES:
            raise ValueError(f"unsupported embeddings dtype: {dtype!r}")
        if (
            not isinstance(shape, list)
            or len(shape) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) or v <= 0 for v in shape)
        ):
            raise ValueError("embeddings shape must be [vocab, dimensions] of positive ints")
        rows, dimensions = shape
        fmt, width = _DTYPES[dtype]
        start, end = offsets
        data = raw[8 + header_len :]
        if (
            isinstance(start, bool) or not isinstance(start, int)
            or isinstance(end, bool) or not isinstance(end, int)
            or not 0 <= start <= end <= len(data)
            or end - start != rows * dimensions * width
        ):
            raise ValueError("embeddings data_offsets do not match shape and dtype")
        chunk = data[start:end]
        if fmt is not None:
            count = rows * dimensions
            return array("f", struct.unpack(f"<{count}{fmt}", chunk)), dimensions
        # BF16: widen each 16-bit pattern to the high half of an F32.
        widened = array("I")
        widened.frombytes(
            b"".join(b"\x00\x00" + chunk[i : i + 2] for i in range(0, len(chunk), 2))
        )
        return array("f", widened.tobytes()), dimensions

    def _token_ids(self, text: str) -> list[int]:
        lowered = unicodedata.normalize("NFD", text[:_MAX_CHARS].casefold())
        cleaned = "".join(
            char
            for char in lowered
            if unicodedata.category(char) != "Mn"
            and (char in "\t\n\r" or unicodedata.category(char)[0] != "C")
        )
        words: list[str] = []
        current: list[str] = []
        for char in cleaned:
            if char.isspace():
                if current:
                    words.append("".join(current))
                    current = []
            elif _is_punctuation(char):
                if current:
                    words.append("".join(current))
                    current = []
                words.append(char)
            else:
                current.append(char)
        if current:
            words.append("".join(current))

        ids: list[int] = []
        for word in words:
            if len(word) > _MAX_WORD_CHARS:
                if self._unk_id is not None:
                    ids.append(self._unk_id)
                continue
            pieces: list[int] = []
            start = 0
            while start < len(word):
                end = len(word)
                found = None
                while start < end:
                    piece = word[start:end] if start == 0 else "##" + word[start:end]
                    if piece in self._vocab:
                        found = self._vocab[piece]
                        break
                    end -= 1
                if found is None:
                    pieces = []
                    break
                pieces.append(found)
                start = end
            if pieces:
                ids.extend(pieces)
            elif self._unk_id is not None:
                ids.append(self._unk_id)
        return ids

    def embed(self, text: str) -> tuple[float, ...]:
        """Return the L2-normalised mean of token vectors (zero if no tokens)."""
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        cached = self._cache.get(text)
        if cached is not None:
            return cached
        ids = self._token_ids(text)
        vector = [0.0] * self.dimensions
        if not ids:
            return self._remember(text, tuple(vector))
        matrix, dimensions = self._matrix, self.dimensions
        for token_id in ids:
            base = token_id * dimensions
            for offset in range(dimensions):
                vector[offset] += matrix[base + offset]
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            return self._remember(text, tuple(vector))
        return self._remember(text, tuple(value / norm for value in vector))

    def _remember(self, text: str, vector: tuple[float, ...]) -> tuple[float, ...]:
        # Bounded memo: hybrid retrieval re-embeds every candidate per query,
        # so identical texts recur constantly; FIFO eviction keeps it simple.
        if self._cache_size and len(text) <= _MAX_CHARS:
            if len(self._cache) >= self._cache_size:
                self._cache.pop(next(iter(self._cache)))
            self._cache[text] = vector
        return vector
