"""Deterministic hashing embedder (retrieval-quality hard cases)."""

import math

import pytest

from aurix.memory.hash_embedder import HashingEmbedder
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory


def _cosine(left, right):
    return sum(a * b for a, b in zip(left, right, strict=True))


def test_deterministic_normalised_and_validated():
    embedder = HashingEmbedder(dimensions=128)
    first = embedder.embed("expiring records purging")
    assert first == HashingEmbedder(dimensions=128).embed("expiring records purging")
    assert len(first) == 128
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0, rel_tol=1e-9)
    assert embedder.embed("") == tuple([0.0] * 128)
    with pytest.raises(ValueError, match="dimensions"):
        HashingEmbedder(dimensions=4)
    with pytest.raises(ValueError, match="ngram_range"):
        HashingEmbedder(ngram_range=(5, 3))
    with pytest.raises(TypeError, match="string"):
        embedder.embed(None)  # type: ignore[arg-type]


def test_morphological_variants_closer_than_unrelated():
    embedder = HashingEmbedder()
    query = embedder.embed("expiring record purging")
    relevant = embedder.embed("memory records expire after their ttl and can be purged")
    unrelated = embedder.embed("invoice total sums item prices with tax")
    assert _cosine(query, relevant) > _cosine(query, unrelated)


def test_hybrid_retrieval_finds_morphological_match_lexical_misses(tmp_path):
    store = SQLiteMemory(tmp_path / "memory.db")
    ttl_id = store.add("bench", "memory records expire after their ttl and can be purged")
    store.add("bench", "invoice total sums item prices with tax")
    store.add("bench", "clamp bounds a value to the inclusive low high range")
    query = "expiring record purging"
    assert retrieve_memories(store, query, scope="bench", limit=3) == []
    hybrid = retrieve_memories(
        store, query, scope="bench", limit=3, embedder=HashingEmbedder()
    )
    assert hybrid[0]["id"] == ttl_id
    assert hybrid[0]["retrieval_mode"] == "hybrid"


def test_min_score_cutoff_drops_unrelated_hybrid_candidates(tmp_path):
    store = SQLiteMemory(tmp_path / "memory.db")
    ttl_id = store.add("bench", "memory records expire after their ttl and can be purged")
    store.add("bench", "invoice total sums item prices with tax")
    store.add("bench", "clamp bounds a value to the inclusive low high range")
    query = "expiring record purging"
    embedder = HashingEmbedder()
    uncut = retrieve_memories(store, query, scope="bench", limit=3, embedder=embedder)
    assert len(uncut) == 3  # default min_score=0 keeps every candidate
    cut = retrieve_memories(
        store, query, scope="bench", limit=3, embedder=embedder, min_score=0.21
    )
    assert [r["id"] for r in cut] == [ttl_id]
    # A query with nothing relevant in the corpus returns nothing at the
    # calibrated cutoff instead of the least-unrelated records.
    negative = retrieve_memories(
        store,
        "volcano eruption magma tectonic plates",
        scope="bench",
        limit=3,
        embedder=embedder,
        min_score=0.21,
    )
    assert negative == []


def test_min_score_validated_and_applies_to_lexical_mode(tmp_path):
    store = SQLiteMemory(tmp_path / "memory.db")
    store.add("bench", "invoice total sums item prices with tax")
    with pytest.raises(ValueError, match="min_score"):
        retrieve_memories(store, "invoice", scope="bench", min_score=-0.1)
    with pytest.raises(ValueError, match="min_score"):
        retrieve_memories(store, "invoice", scope="bench", min_score=float("nan"))
    assert retrieve_memories(store, "invoice unknown", scope="bench", min_score=0.9) == []
    assert len(retrieve_memories(store, "invoice unknown", scope="bench")) == 1
