"""Deterministic CPU-only hashing embedder (no model, no tokens, no GPU).

Backlog origin: research/retrieval-quality/README.md — harder cases
(paraphrases without shared tokens) must be measured before any
vector/hybrid retrieval change enters, and docs/ARCHITECTURE.md (vector
search only after a benchmark justifies it). This is the cheapest possible
candidate behind the existing ``TextEmbedder`` protocol: signed feature
hashing over word tokens plus character n-grams, so morphological variants
(``expiring``/``expire``, ``verified``/``verification``) share features even
when no exact token matches.

Limits, stated plainly: this is string similarity, not semantics. True
synonym paraphrases with no shared stems (``cap a number`` vs ``clamp
bounds``) get no signal from it, and hash collisions add noise that grows
as ``dimensions`` shrinks. It is deterministic across runs and machines
(blake2b, never the salted builtin ``hash``), needs no download, and its
only cost is a fixed-size float vector per text. Whether it earns a place
in the default path is a benchmark question; see
``research/retrieval-quality/run_hard.py``.
"""

from __future__ import annotations

import hashlib
import math
import re

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_CHARS = 20_000


class HashingEmbedder:
    """Signed feature-hashing embedder over tokens and character n-grams."""

    def __init__(
        self,
        *,
        dimensions: int = 512,
        ngram_range: tuple[int, int] = (3, 5),
        token_weight: float = 2.0,
    ) -> None:
        if isinstance(dimensions, bool) or not isinstance(dimensions, int):
            raise TypeError("dimensions must be an integer")
        if not 16 <= dimensions <= 8192:
            raise ValueError("dimensions must be between 16 and 8192")
        low, high = ngram_range
        if not (1 <= low <= high <= 8):
            raise ValueError("ngram_range must satisfy 1 <= low <= high <= 8")
        if not math.isfinite(token_weight) or token_weight <= 0:
            raise ValueError("token_weight must be positive and finite")
        self.dimensions = dimensions
        self.ngram_range = (low, high)
        self.token_weight = float(token_weight)

    def _features(self, text: str) -> list[tuple[str, float]]:
        tokens = [t.casefold() for t in _TOKEN_RE.findall(text[:_MAX_CHARS]) if len(t) > 1]
        features: list[tuple[str, float]] = [(f"w:{token}", self.token_weight) for token in tokens]
        low, high = self.ngram_range
        for token in tokens:
            padded = f"#{token}#"
            for size in range(low, high + 1):
                for start in range(len(padded) - size + 1):
                    features.append((f"g:{padded[start:start + size]}", 1.0))
        return features

    def embed(self, text: str) -> tuple[float, ...]:
        """Return an L2-normalised embedding; empty text gives a zero vector.

        Note: ``retrieve_memories`` rejects zero vectors, so an empty query
        or document fails loudly there instead of ranking arbitrarily.
        """
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        vector = [0.0] * self.dimensions
        for feature, weight in self._features(text):
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[bucket] += sign * weight
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            return tuple(vector)
        return tuple(value / norm for value in vector)
