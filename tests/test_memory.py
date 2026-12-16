import pytest

from aurix.memory.sqlite import SQLiteMemory


def test_memory_add_and_search(tmp_path):
    memory = SQLiteMemory(tmp_path / "memory.db")
    record_id = memory.add("repo:demo", "Fix the flaky authentication test", {"source": "test"})
    results = memory.search("authentication", scope="repo:demo")
    assert results[0]["id"] == record_id
    assert results[0]["metadata"]["source"] == "test"


def test_memory_rejects_empty_values(tmp_path):
    memory = SQLiteMemory(tmp_path / "memory.db")
    with pytest.raises(ValueError):
        memory.add("", "content")


def test_retrieval_ranks_relevant_records_above_recent_irrelevant(tmp_path):
    from aurix.memory.retrieval import retrieve_memories

    memory = SQLiteMemory(tmp_path / "memory.db")
    memory.add("repo:demo", "authentication bug fixed by refreshing JWT")
    memory.add("repo:demo", "unrelated documentation cleanup")
    memory.add("repo:demo", "authentication regression in token refresh")
    results = retrieve_memories(memory, "authentication regression", scope="repo:demo")
    assert len(results) == 2
    assert results[0]["content"] == "authentication regression in token refresh"
    assert results[0]["relevance_score"] > results[1]["relevance_score"]
    assert results[0]["matched_terms"] == ["authentication", "regression"]


def test_retrieval_is_scope_filtered_and_bounded(tmp_path):
    from aurix.memory.retrieval import retrieve_memories

    memory = SQLiteMemory(tmp_path / "memory.db")
    memory.add("repo:one", "authentication " + "detail " * 300)
    memory.add("repo:two", "authentication in another repository")
    results = retrieve_memories(
        memory, "authentication", scope="repo:one", limit=1, max_content_chars=100
    )
    assert len(results) == 1
    assert results[0]["scope"] == "repo:one"
    assert len(results[0]["content"]) == 100
    assert results[0]["content_truncated"] is True


def test_retrieval_rejects_query_without_tokens(tmp_path):
    from aurix.memory.retrieval import retrieve_memories

    memory = SQLiteMemory(tmp_path / "memory.db")
    with pytest.raises(ValueError, match="at least one token"):
        retrieve_memories(memory, "!!!", scope="repo:demo")


def test_hybrid_retrieval_can_find_semantic_match_without_shared_terms(tmp_path):
    from aurix.memory.retrieval import retrieve_memories

    class FakeEmbedder:
        def embed(self, text):
            vectors = {
                "car repair": [1.0, 0.0],
                "automobile mechanic diagnosis": [1.0, 0.0],
                "car repair guide": [-1.0, 0.0],
            }
            return vectors[text]

    memory = SQLiteMemory(tmp_path / "memory.db")
    memory.add("repo:demo", "automobile mechanic diagnosis")
    memory.add("repo:demo", "car repair guide")
    results = retrieve_memories(
        memory, "car repair", scope="repo:demo", embedder=FakeEmbedder(), lexical_weight=0.4
    )
    assert results[0]["content"] == "automobile mechanic diagnosis"
    assert results[0]["retrieval_mode"] == "hybrid"
    assert results[0]["matched_terms"] == []
    assert results[0]["semantic_score"] == 1.0


def test_hybrid_retrieval_rejects_mismatched_embedding_dimensions(tmp_path):
    from aurix.memory.retrieval import retrieve_memories

    class BadEmbedder:
        def embed(self, text):
            return [1.0] if text == "auth regression" else [1.0, 0.0]

    memory = SQLiteMemory(tmp_path / "memory.db")
    memory.add("repo:demo", "auth regression detected")
    with pytest.raises(ValueError, match="dimensions do not match"):
        retrieve_memories(memory, "auth regression", scope="repo:demo", embedder=BadEmbedder())


def test_chunked_embedding_scores_best_window_not_diluted_record(tmp_path):
    from aurix.memory.retrieval import retrieve_memories

    class WindowEmbedder:
        # Relevant only when the window is mostly the needle sentence.
        def embed(self, text):
            return [1.0, 0.0] if text.count("needle") >= 2 and len(text) < 200 else [0.0, 1.0]

    memory = SQLiteMemory(tmp_path / "memory.db")
    long_record = ("filler words about nothing relevant here. " * 30) + "needle needle fact"
    memory.add("repo:demo", long_record)
    memory.add("repo:demo", "short unrelated note")
    whole = retrieve_memories(
        memory, "needle needle", scope="repo:demo", embedder=WindowEmbedder(), lexical_weight=0.05
    )
    chunked = retrieve_memories(
        memory,
        "needle needle",
        scope="repo:demo",
        embedder=WindowEmbedder(),
        lexical_weight=0.05,
        embed_chunk_chars=100,
    )
    assert whole[0]["semantic_score"] == 0.5  # diluted: orthogonal whole record
    assert chunked[0]["content"].startswith("filler")
    assert chunked[0]["semantic_score"] == 1.0
    assert chunked[0]["semantic_chunks"] > 1
    assert "semantic_chunks" not in whole[0]


def test_chunked_embedding_requires_embedder_and_bounds(tmp_path):
    from aurix.memory.retrieval import retrieve_memories

    class FakeEmbedder:
        def embed(self, text):
            return [1.0, 0.0]

    memory = SQLiteMemory(tmp_path / "memory.db")
    memory.add("repo:demo", "some content here")
    with pytest.raises(ValueError, match="requires an embedder"):
        retrieve_memories(memory, "content", scope="repo:demo", embed_chunk_chars=100)
    with pytest.raises(ValueError, match="between 50 and 20000"):
        retrieve_memories(
            memory, "content", scope="repo:demo", embedder=FakeEmbedder(), embed_chunk_chars=10
        )


def test_chunks_overlap_and_cap():
    from aurix.memory.retrieval import _chunks

    assert _chunks("short", 100) == ["short"]
    windows = _chunks("word " * 400, 100)
    assert 1 < len(windows) <= 64
    assert all(len(window) <= 100 for window in windows)
    assert len(_chunks("x" * 500_000, 50)) == 64


def test_retrieval_evaluation_metrics(tmp_path):
    from aurix.memory.retrieval import evaluate_retrieval

    results = [{"id": 9}, {"id": 4}, {"id": 3}]
    metrics = evaluate_retrieval(results, {4, 9}, k=2)
    assert metrics == {
        "precision_at_2": 1.0,
        "recall_at_2": 1.0,
        "reciprocal_rank": 1.0,
        "relevant_found": 2,
        "relevant_total": 2,
    }


def test_retrieval_evaluation_rejects_nonpositive_k():
    from aurix.memory.retrieval import evaluate_retrieval

    with pytest.raises(ValueError, match="at least 1"):
        evaluate_retrieval([], set(), k=0)


def test_memory_evidence_metadata_is_persisted_and_validated(tmp_path):
    memory = SQLiteMemory(tmp_path / "memory.db")
    record_id = memory.add(
        "repo:demo",
        "The regression test passed",
        {"kind": "test_result", "confidence": 1.0, "source": "ci"},
    )
    result = memory.search("regression", scope="repo:demo")[0]
    assert result["id"] == record_id
    assert result["metadata"]["kind"] == "test_result"
    assert result["metadata"]["confidence"] == 1.0
    assert result["metadata"]["source"] == "ci"


@pytest.mark.parametrize(
    "metadata",
    [
        {"kind": "certainty"},
        {"confidence": -0.1},
        {"confidence": 1.1},
        {"confidence": True},
        {"confidence": "0.9"},
    ],
)
def test_memory_rejects_invalid_evidence_metadata(tmp_path, metadata):
    memory = SQLiteMemory(tmp_path / "memory.db")
    with pytest.raises(ValueError):
        memory.add("repo:demo", "A memory", metadata)


def test_memory_accepts_legacy_custom_metadata(tmp_path):
    memory = SQLiteMemory(tmp_path / "memory.db")
    memory.add("repo:demo", "Legacy metadata remains valid", {"source": "old-client", "custom": 7})
    assert memory.search("Legacy", scope="repo:demo")[0]["metadata"] == {
        "source": "old-client",
        "custom": 7,
    }


def test_memory_delete_and_clear_are_scope_limited(tmp_path):
    memory = SQLiteMemory(tmp_path / "memory.db")
    first = memory.add("repo:one", "first memory")
    second = memory.add("repo:one", "second memory")
    other = memory.add("repo:two", "other memory")
    assert memory.delete(first, scope="repo:wrong") is False
    assert memory.delete(first, scope="repo:one") is True
    assert memory.delete(first) is False
    assert [item["id"] for item in memory.search("memory", scope="repo:one")] == [second]
    assert memory.clear(scope="repo:one") == 1
    assert [item["id"] for item in memory.search("memory")] == [other]


def test_memory_delete_rejects_invalid_identifier(tmp_path):
    memory = SQLiteMemory(tmp_path / "memory.db")
    with pytest.raises(ValueError, match="positive integer"):
        memory.delete(True)


def test_memory_ttl_expires_from_search_and_purges(tmp_path):
    import sqlite3

    from aurix.memory.sqlite import SQLiteMemory

    store = SQLiteMemory(tmp_path / "memory.db")
    store.add("s", "fresh fact about widgets", {"ttl_seconds": 3600, "source": "test"})
    expired_id = store.add("s", "stale fact about widgets", {"ttl_seconds": 60})
    store.add("s", "permanent fact about widgets")
    with sqlite3.connect(store.path) as conn:
        conn.execute(
            "UPDATE memories SET created_at = datetime('now', '-120 seconds') WHERE id = ?",
            (expired_id,),
        )
    contents = [r["content"] for r in store.search("widgets", scope="s")]
    assert "stale fact about widgets" not in contents
    assert len(contents) == 2
    assert store.purge_expired(scope="s") == 1
    assert store.purge_expired(scope="s") == 0
    assert len(store.search("widgets", scope="s")) == 2


def test_memory_metadata_ttl_and_source_validation(tmp_path):
    import pytest

    from aurix.memory.sqlite import SQLiteMemory

    store = SQLiteMemory(tmp_path / "memory.db")
    for bad in ({"ttl_seconds": 0}, {"ttl_seconds": "60"}, {"ttl_seconds": True},
                {"source": ""}, {"source": 3}):
        with pytest.raises(ValueError):
            store.add("s", "content", bad)


def test_candidate_limit_beyond_100_reaches_oldest_records(tmp_path):
    """--memory-candidates documents 1-500; the backend must not cap at 100.

    Regression: SQLite/Postgres search silently capped limit at 100, so
    retrieve_memories(candidate_limit=500) could never rank records older
    than the 100 most recent, whatever the operator asked for.
    """
    from aurix.memory.retrieval import retrieve_memories

    memory = SQLiteMemory(tmp_path / "memory.db")
    oldest_id = memory.add("repo:demo", "xylophone quasar jamboree unique oldest fact")
    for i in range(149):
        memory.add("repo:demo", f"routine filler record number {i}")
    assert len(memory.search("", scope="repo:demo", limit=500)) == 150
    narrow = retrieve_memories(
        memory, "xylophone quasar", scope="repo:demo", candidate_limit=100
    )
    assert narrow == []  # oldest record is outside the 100-record window
    wide = retrieve_memories(
        memory, "xylophone quasar", scope="repo:demo", candidate_limit=500
    )
    assert [r["id"] for r in wide] == [oldest_id]


def test_retrieval_evaluation_duplicates_count_once():
    from aurix.memory.retrieval import evaluate_retrieval

    metrics = evaluate_retrieval([{"id": 1}, {"id": 1}, {"id": 1}], {1}, k=3)
    assert metrics["recall_at_3"] == 1.0
    assert metrics["relevant_found"] == 1
    assert metrics["precision_at_3"] == round(1 / 3, 4)
    # Dedup before top-k, matching the evaluation harness: id 2 is rank 2.
    metrics = evaluate_retrieval([{"id": 1}, {"id": 1}, {"id": 2}], {2}, k=2)
    assert metrics["recall_at_2"] == 1.0
    assert metrics["reciprocal_rank"] == 0.5
    for results, relevant, k in (
        ([{"id": True}], {1}, 1),
        ([{"id": 1}], {True}, 1),
        (["x"], {1}, 1),
        (None, {1}, 1),
        ([{"id": 1}], "1", 1),
        ([{"id": 1}], {1}, 2.5),
        ([{"id": 1}], {1}, True),
    ):
        with pytest.raises(ValueError):
            evaluate_retrieval(results, relevant, k=k)


class _StubStore:
    def __init__(self, records):
        self.records = records

    def search(self, query, *, scope=None, limit=10):
        return self.records


def test_retrieval_dedupes_duplicate_ids_keeping_best():
    from aurix.memory.retrieval import retrieve_memories

    store = _StubStore([
        {"id": 1, "scope": "s", "content": "auth only"},
        {"id": 1, "scope": "s", "content": "auth regression"},
        {"id": 2, "scope": "s", "content": "auth other"},
    ])
    results = retrieve_memories(store, "auth regression", scope="s", limit=2)
    # Best occurrence of id 1 wins; the duplicate frees its limit slot for id 2.
    assert [r["id"] for r in results] == [1, 2]
    assert results[0]["content"] == "auth regression"


@pytest.mark.parametrize(
    "records",
    [
        "nope",
        None,
        [{"id": 1, "content": "auth"}, 42],
        [{"id": True, "content": "auth"}],
        [{"content": "auth"}],
        [{"id": 1, "content": 123}],
        [{"id": 1}],
        [{"id": 1, "scope": "other", "content": "auth"}],
    ],
)
def test_retrieval_rejects_malformed_store_output(records):
    from aurix.memory.retrieval import retrieve_memories

    with pytest.raises(ValueError):
        retrieve_memories(_StubStore(records), "auth", scope="s")


def test_retrieval_rejects_store_output_over_candidate_limit():
    from aurix.memory.retrieval import retrieve_memories

    store = _StubStore([{"id": i, "content": "auth"} for i in range(3)])
    with pytest.raises(ValueError, match="candidate_limit"):
        retrieve_memories(store, "auth", scope="s", limit=1, candidate_limit=2)


def test_retrieval_rejects_malformed_parameters_before_search():
    from aurix.memory.retrieval import retrieve_memories

    class CountingStore:
        calls = 0

        def search(self, query, *, scope=None, limit=10):
            type(self).calls += 1
            return [{"id": 1, "scope": "s", "content": "auth regression"}]

    store = CountingStore()
    bad_kwargs = [
        {"limit": True}, {"limit": "1"}, {"limit": 1.9}, {"limit": None},
        {"candidate_limit": "10"}, {"candidate_limit": float("inf")},
        {"max_content_chars": 100.0}, {"lexical_weight": "0.5"},
        {"lexical_weight": True}, {"min_score": "0"}, {"min_score": None},
        {"pt_en_expansion": "false"}, {"pt_en_expansion": 1},
        {"embedder": object()}, {"embedder": type("E", (), {"embed": 1})()},
        {"embed_chunk_chars": "100"},
    ]
    for kwargs in bad_kwargs:
        with pytest.raises(ValueError):
            retrieve_memories(store, "auth", scope="s", **kwargs)
    for bad_store, bad_query in [(None, "auth"), (object(), "auth"), (store, None), (store, 123)]:
        with pytest.raises(ValueError):
            retrieve_memories(bad_store, bad_query, scope="s")
    assert CountingStore.calls == 0  # fail closed: store never touched
    # Historical clamping / int-as-float behaviour is preserved.
    assert retrieve_memories(store, "auth", scope="s", limit=0, lexical_weight=1, min_score=0)
    assert retrieve_memories(store, "auth", scope="s", limit=999)[0]["id"] == 1


def test_retrieval_accepts_falsy_embedder():
    from aurix.memory.retrieval import retrieve_memories

    class FalsyEmbedder:
        def __bool__(self):
            return False

        def embed(self, text):
            return [1.0, 0.0]

    store = _StubStore([{"id": 1, "scope": "s", "content": "auth regression"}])
    results = retrieve_memories(store, "auth", scope="s", embedder=FalsyEmbedder())
    assert results[0]["retrieval_mode"] == "hybrid"


@pytest.mark.parametrize(
    "bad_vector",
    [
        "12", b"12", bytearray(b"12"), memoryview(b"12"), {"a": 1.0}, {1.0, 0.0},
        [True, 0.0], ["1.0", 0.0], [None, 0.0], [10**400, 0], 1.0, None,
    ],
)
def test_hybrid_retrieval_rejects_coerced_embeddings_fail_closed(bad_vector):
    # Regression: float() coerced "12"->(1,2), True->1.0, "1.0"->1.0, so a
    # malformed embedder ranked on invented numbers instead of failing.
    from aurix.memory.retrieval import retrieve_memories

    class BadQueryEmbedder:
        def embed(self, text):
            return bad_vector

    class BadDocumentEmbedder:
        def embed(self, text):
            return [1.0, 0.0] if text == "auth" else bad_vector

    store = _StubStore([{"id": 1, "scope": "s", "content": "auth regression"}])
    for embedder in (BadQueryEmbedder(), BadDocumentEmbedder()):
        with pytest.raises(ValueError, match="embedding"):
            retrieve_memories(store, "auth", scope="s", embedder=embedder)
    # Genuine numeric sequences (ints included) keep working unchanged.
    class IntEmbedder:
        def embed(self, text):
            return (1, 0)

    assert retrieve_memories(store, "auth", scope="s", embedder=IntEmbedder())


def test_hybrid_retrieval_bounds_embedding_dimensions_fail_closed():
    # Regression: tuple(value) materialised a huge/infinite embedder
    # iterable unbounded (hang/OOM) before validation; cap is 8192 dims,
    # as in the hash embedder, and consumption must stop at the cap.
    from aurix.memory.retrieval import retrieve_memories

    consumed = 0

    def endless():
        nonlocal consumed
        while True:
            consumed += 1
            yield 1.0

    class EndlessEmbedder:
        def embed(self, text):
            return endless()

    store = _StubStore([{"id": 1, "scope": "s", "content": "auth regression"}])
    with pytest.raises(ValueError, match="8192"):
        retrieve_memories(store, "auth", scope="s", embedder=EndlessEmbedder())
    assert consumed <= 8193

    class MaxEmbedder:
        def embed(self, text):
            return [1.0] + [0.0] * 8191

    assert retrieve_memories(store, "auth", scope="s", embedder=MaxEmbedder())


def test_hybrid_cosine_is_overflow_safe_for_huge_finite_embeddings():
    # Regression: squaring ~1e308 components overflowed the norm to inf,
    # similarity became NaN and the clamp reported semantic_score 1.0
    # (perfect) even for an orthogonal document.
    from aurix.memory.retrieval import retrieve_memories

    class HugeEmbedder:
        def embed(self, text):
            return [1e308, 0.0] if text == "auth" else [0.0, 1e308]

    store = _StubStore([{"id": 1, "scope": "s", "content": "auth regression"}])
    results = retrieve_memories(store, "auth", scope="s", embedder=HugeEmbedder())
    assert results[0]["semantic_score"] == 0.5  # orthogonal -> mapped cosine 0

    class HugeSameEmbedder:
        def embed(self, text):
            return [1e308, 1e308]

    results = retrieve_memories(store, "auth", scope="s", embedder=HugeSameEmbedder())
    assert results[0]["semantic_score"] == 1.0


@pytest.mark.parametrize("bad_scope", ["", "   ", 123, True, b"repo:one"])
def test_memory_store_rejects_malformed_scope_fail_closed(tmp_path, bad_scope):
    # Regression: search(scope="") was falsy-checked and returned every
    # scope; malformed scope must raise before any read or deletion.
    memory = SQLiteMemory(tmp_path / "memory.db")
    record_id = memory.add("repo:one", "alpha memory")
    memory.add("repo:two", "alpha secret")
    with pytest.raises(ValueError, match="scope"):
        memory.search("alpha", scope=bad_scope)
    with pytest.raises(ValueError, match="scope"):
        memory.delete(record_id, scope=bad_scope)
    with pytest.raises(ValueError, match="scope"):
        memory.purge_expired(scope=bad_scope)
    with pytest.raises(ValueError, match="scope"):
        memory.clear(scope=bad_scope)
    assert len(memory.search("alpha")) == 2  # nothing read widened/deleted


@pytest.mark.parametrize("bad_query,bad_limit", [(123, 10), (None, 10), ("alpha", "1"),
                                                 ("alpha", True), ("alpha", 1.9), ("alpha", None)])
def test_memory_search_rejects_malformed_query_and_limit(tmp_path, bad_query, bad_limit):
    memory = SQLiteMemory(tmp_path / "memory.db")
    memory.add("repo:one", "alpha memory")
    with pytest.raises(ValueError):
        memory.search(bad_query, limit=bad_limit)
    # Historical clamping of valid ints is preserved.
    assert len(memory.search("alpha", limit=0)) == 1
    assert len(memory.search("alpha", limit=10_000)) == 1


def test_postgres_store_validates_before_connecting():
    # No DB needed: malformed params raise ValueError, never reach _connect.
    from aurix.memory.postgres import PostgresMemory

    store = PostgresMemory.__new__(PostgresMemory)
    for call in (
        lambda: store.search("alpha", scope=""),
        lambda: store.search(123),
        lambda: store.search("alpha", limit="1"),
        lambda: store.delete(1, scope=""),
        lambda: store.purge_expired(scope=123),
        lambda: store.clear(scope="   "),
    ):
        with pytest.raises(ValueError):
            call()


@pytest.mark.parametrize("bad_metadata", [
    {"x": float("nan")}, {"x": float("inf")}, {"x": [{"y": float("-inf")}]},
    {1: "a"}, {True: "a"}, {"x": b"a"}, {"x": {1, 2}}, {"x": object()},
])
def test_memory_add_rejects_non_json_metadata_fail_closed(tmp_path, bad_metadata):
    # Regression: NaN/Infinity were stored by SQLite as invalid JSON tokens
    # (Postgres jsonb rejects them), non-string keys were silently coerced,
    # and bytes/set crashed with TypeError after validation passed.
    memory = SQLiteMemory(tmp_path / "memory.db")
    with pytest.raises(ValueError, match="metadata"):
        memory.add("repo:one", "alpha memory", bad_metadata)
    assert memory.search("alpha") == []  # nothing persisted
    cyclic = {}
    cyclic["self"] = cyclic
    with pytest.raises(ValueError, match="metadata"):
        memory.add("repo:one", "alpha memory", cyclic)


def test_memory_add_preserves_valid_json_metadata(tmp_path):
    memory = SQLiteMemory(tmp_path / "memory.db")
    metadata = {"kind": "fact", "confidence": 1, "tags": ("a", "b"),
                "nested": {"n": 2, "ok": True, "none": None}}
    memory.add("repo:one", "alpha memory", metadata)
    stored = memory.search("alpha")[0]["metadata"]
    assert stored == {"kind": "fact", "confidence": 1.0, "tags": ["a", "b"],
                      "nested": {"n": 2, "ok": True, "none": None}}


def test_retrieval_bm25_opt_in_ranks_rare_term_and_length():
    from aurix.memory.retrieval import retrieve_memories

    # "common" in most records (low IDF), "rare" in one; ids 1-2 each match
    # one query term, so coverage scoring ties and recency puts id 2 first.
    store = _StubStore([
        {"id": 1, "scope": "s", "content": "rare finding noted"},
        {"id": 2, "scope": "s", "content": "common filler words here"},
        {"id": 3, "scope": "s", "content": "common other stuff entirely"},
        {"id": 4, "scope": "s", "content": "common more unrelated text"},
    ])
    default = retrieve_memories(store, "rare common", scope="s")
    assert default[0]["id"] == 4  # tie broken by recency and "bm25_score" not in default[0]
    ranked = retrieve_memories(store, "rare common", scope="s", bm25=True)
    assert ranked[0]["id"] == 1  # rare term outweighs common-only match
    assert ranked[0]["bm25_score"] > ranked[1]["bm25_score"] > 0
    assert all(0 < r["lexical_score"] <= 1.25 for r in ranked)
    # Length normalisation: same tf, shorter record scores higher.
    store2 = _StubStore([
        {"id": 1, "scope": "s", "content": "auth " + "filler " * 40},
        {"id": 2, "scope": "s", "content": "auth fix"},
        {"id": 3, "scope": "s", "content": "unrelated record text"},
    ])
    assert retrieve_memories(store2, "auth", scope="s", bm25=True)[0]["id"] == 2
    # TF saturates: 20x repetition scores < 3x a single mention, not 20x.
    store3 = _StubStore([
        {"id": 1, "scope": "s", "content": "auth " * 20},
        {"id": 2, "scope": "s", "content": "auth " + "filler " * 19},
        {"id": 3, "scope": "s", "content": "unrelated record text here"},
    ])
    r = {x["id"]: x for x in retrieve_memories(store3, "auth", scope="s", bm25=True)}
    assert r[2]["bm25_score"] < r[1]["bm25_score"] < 3 * r[2]["bm25_score"]


def test_retrieval_bm25_rejects_non_bool_before_search():
    from aurix.memory.retrieval import retrieve_memories

    class CountingStore:
        calls = 0

        def search(self, query, *, scope=None, limit=10):
            type(self).calls += 1
            return [{"id": 1, "scope": "s", "content": "auth"}]

    for bad in ("true", 1, None):
        with pytest.raises(ValueError, match="bm25 must be a boolean"):
            retrieve_memories(CountingStore(), "auth", scope="s", bm25=bad)
    assert CountingStore.calls == 0


def test_retrieval_bm25_k1_b_tunable_opt_in_defaults_unchanged():
    from aurix.memory.retrieval import retrieve_memories

    store = _StubStore([
        {"id": 1, "scope": "s", "content": "auth " + "filler " * 40},
        {"id": 2, "scope": "s", "content": "auth fix"},
        {"id": 3, "scope": "s", "content": "unrelated record text"},
    ])
    base = retrieve_memories(store, "auth", scope="s", bm25=True)
    explicit = retrieve_memories(store, "auth", scope="s", bm25=True,
                                 bm25_k1=1.5, bm25_b=0.75)
    assert [(r["id"], r["bm25_score"]) for r in base] == \
        [(r["id"], r["bm25_score"]) for r in explicit]
    # b=0 disables length normalisation: equal tf -> equal raw score.
    no_len = {r["id"]: r["bm25_score"] for r in retrieve_memories(
        store, "auth", scope="s", bm25=True, bm25_b=0.0)}
    assert no_len[1] == no_len[2] > 0
    # k1=0: tf beyond first mention adds nothing (score == idf).
    store_tf = _StubStore([
        {"id": 1, "scope": "s", "content": "auth auth auth"},
        {"id": 2, "scope": "s", "content": "auth other words"},
        {"id": 3, "scope": "s", "content": "unrelated record text"},
    ])
    flat = {r["id"]: r["bm25_score"] for r in retrieve_memories(
        store_tf, "auth", scope="s", bm25=True, bm25_k1=0.0, bm25_b=0.0)}
    assert flat[1] == flat[2] > 0
    # Non-default params without bm25, and out-of-range, fail before search.
    for kwargs in ({"bm25_k1": 1.0}, {"bm25_b": 0.5},
                   {"bm25": True, "bm25_k1": 3.1}, {"bm25": True, "bm25_b": -0.1},
                   {"bm25": True, "bm25_k1": True}, {"bm25": True, "bm25_b": "x"}):
        with pytest.raises(ValueError, match="bm25"):
            retrieve_memories(store, "auth", scope="s", **kwargs)


def test_retrieval_bm25_params_fail_closed_and_empty_corpus():
    import math

    from aurix.memory.retrieval import retrieve_memories

    class CountingStore:
        calls = 0

        def search(self, query, *, scope=None, limit=10):
            type(self).calls += 1
            return [{"id": 1, "scope": "s", "content": "auth fix"}]

    # Non-finite / non-numeric k1/b fail closed before any store search,
    # with or without bm25=True (no silent NaN ranking, no coercion).
    for kwargs in ({"bm25": True, "bm25_k1": math.nan},
                   {"bm25": True, "bm25_b": math.inf},
                   {"bm25": True, "bm25_k1": None},
                   {"bm25_k1": math.nan}, {"bm25_b": -math.inf}):
        with pytest.raises(ValueError, match="bm25"):
            retrieve_memories(CountingStore(), "auth", scope="s", **kwargs)
    assert CountingStore.calls == 0
    # Empty / tokenless corpus: no division by zero, no invented results.
    assert retrieve_memories(_StubStore([]), "auth", scope="s", bm25=True) == []
    tokenless = _StubStore([{"id": 1, "scope": "s", "content": "a b !"},
                            {"id": 2, "scope": "s", "content": ""}])
    assert retrieve_memories(tokenless, "auth", scope="s", bm25=True) == []


def test_retrieval_bounds_query_and_candidate_content_fail_closed():
    # Regression: dims/candidates were capped but text was not, so an
    # unbounded query or 500 huge candidate records were tokenised (and
    # embedded) whole before any limit applied -- hang/OOM, not bounded.
    from aurix.memory.retrieval import retrieve_memories

    class CountingStore:
        calls = 0

        def search(self, query, *, scope=None, limit=10):
            type(self).calls += 1
            return [{"id": 1, "scope": "s", "content": "auth fix"}]

    with pytest.raises(ValueError, match="10000"):
        retrieve_memories(CountingStore(), "auth " * 2001, scope="s")
    assert CountingStore.calls == 0  # oversized query: store never touched
    # Boundary query (exactly 10000 chars) and normal ranking unchanged.
    assert retrieve_memories(CountingStore(), "auth " * 2000, scope="s")
    huge = _StubStore([{"id": 1, "scope": "s", "content": "auth " * 200_001}])
    with pytest.raises(ValueError, match="1000000"):
        retrieve_memories(huge, "auth", scope="s")
    # Aggregate cap: each record under 1M, total over 10M.
    many = _StubStore([
        {"id": i, "scope": "s", "content": "auth " * 190_000} for i in range(11)
    ])
    with pytest.raises(ValueError, match="10000000"):
        retrieve_memories(many, "auth", scope="s", candidate_limit=50)


def test_retrieval_bm25_df_tf_exact_and_bounded_at_scale():
    # Regression: df used list membership and tf list.count, i.e.
    # O(query_tokens x candidates x doc_tokens) inside the text caps.
    # Set/Counter lookups must give byte-identical scores (repeated terms
    # included) and stay correct for a wide query over many long docs.
    import math

    from aurix.memory.retrieval import retrieve_memories

    store = _StubStore([
        {"id": 1, "scope": "s", "content": "auth auth auth beta"},
        {"id": 2, "scope": "s", "content": "auth beta beta"},
        {"id": 3, "scope": "s", "content": "gamma delta"},
    ])
    ranked = {r["id"]: r for r in retrieve_memories(store, "auth beta", scope="s", bm25=True)}
    idf = math.log(1.6)  # df=2 of 3 for both terms
    expected1 = idf * (7.5 / 4.875 + 2.5 / 2.875)  # avgdl=3, norm=1.25
    assert ranked[1]["bm25_score"] == round(expected1, 4)
    assert ranked[2]["bm25_score"] > ranked[1]["bm25_score"] > 0  # length norm
    assert 3 not in ranked

    docs = [
        {"id": i, "scope": "s",
         "content": " ".join(f"filler{j}" for j in range(1000)) + (" needle" if i == 7 else "")}
        for i in range(100)
    ]
    wide_query = " ".join(f"absent{j}" for j in range(500)) + " needle"
    top = retrieve_memories(_StubStore(docs), wide_query, scope="s",
                            bm25=True, candidate_limit=100)
    assert [r["id"] for r in top] == [7]
