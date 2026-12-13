"""Static (Model2Vec-style) embedder: loader, WordPiece, mean pooling.

Fixtures are tiny synthetic tables written by the test itself — no model
download, no network — so CI proves the runtime mechanics, while semantic
quality is measured only by research/retrieval-quality/run_static.py
against a real, hash-recorded model directory.
"""

import json
import math
import struct

import pytest

from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder

VOCAB = {"[PAD]": 0, "[UNK]": 1, "memory": 2, "records": 3, "expire": 4,
         "##s": 5, "invoice": 6, "total": 7, ".": 8}
# memory/records/expire point one way, invoice/total the other.
ROWS = [
    [0.0, 0.0], [0.1, 0.1], [1.0, 0.0], [0.9, 0.1], [1.0, 0.2],
    [0.0, 0.0], [0.0, 1.0], [0.1, 1.0], [0.0, 0.0],
]


def _write_model(tmp_path, rows=ROWS, vocab=VOCAB, dtype="F32"):
    fmt = {"F32": "f", "F16": "e"}[dtype] if dtype in ("F32", "F16") else None
    if fmt:
        data = b"".join(struct.pack(f"<{len(row)}{fmt}", *row) for row in rows)
    else:  # BF16: high 16 bits of each F32
        data = b"".join(struct.pack("<f", v)[2:] for row in rows for v in row)
    header = json.dumps(
        {"embeddings": {"dtype": dtype, "shape": [len(rows), len(rows[0])],
                        "data_offsets": [0, len(data)]}}
    ).encode()
    (tmp_path / "model.safetensors").write_bytes(struct.pack("<Q", len(header)) + header + data)
    (tmp_path / "tokenizer.json").write_text(
        json.dumps({"model": {"type": "WordPiece", "vocab": vocab}}), encoding="utf-8"
    )
    return tmp_path


def _cosine(left, right):
    return sum(a * b for a, b in zip(left, right, strict=True))


@pytest.mark.parametrize("dtype", ["F32", "F16", "BF16"])
def test_loads_table_and_mean_pools_normalised(tmp_path, dtype):
    embedder = StaticEmbedder(_write_model(tmp_path, dtype=dtype))
    assert embedder.dimensions == 2
    vector = embedder.embed("Memory records expire.")
    assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, rel_tol=1e-6)
    assert _cosine(vector, embedder.embed("memory expire")) > _cosine(
        vector, embedder.embed("invoice total")
    )
    assert embedder.embed("") == (0.0, 0.0)


def test_wordpiece_continuation_and_unknown(tmp_path):
    embedder = StaticEmbedder(_write_model(tmp_path))
    # "records" is in vocab whole; "expires" must split expire + ##s.
    assert embedder._token_ids("expires") == [VOCAB["expire"], VOCAB["##s"]]
    assert embedder._token_ids("zzqq") == [VOCAB["[UNK]"]]
    assert embedder._token_ids("MéMORY") == [VOCAB["memory"]]  # case + accents


def test_rejects_missing_and_mismatched_model(tmp_path):
    with pytest.raises(FileNotFoundError):
        StaticEmbedder(tmp_path)
    _write_model(tmp_path, rows=ROWS[:-1])
    with pytest.raises(ValueError, match="do not match"):
        StaticEmbedder(tmp_path)


def test_rejects_corrupt_weights(tmp_path):
    _write_model(tmp_path)
    (tmp_path / "model.safetensors").write_bytes(b"\x05\x00")
    with pytest.raises(ValueError, match="truncated|header"):
        StaticEmbedder(tmp_path)


def test_hybrid_retrieval_with_static_embedder(tmp_path):
    embedder = StaticEmbedder(_write_model(tmp_path))
    store = SQLiteMemory(tmp_path / "memory.db")
    relevant = store.add("bench", "memory records expire")
    store.add("bench", "invoice total")
    results = retrieve_memories(
        store, "expire memory", scope="bench", limit=2, embedder=embedder
    )
    assert results[0]["id"] == relevant
    with pytest.raises(TypeError, match="string"):
        embedder.embed(None)  # type: ignore[arg-type]


def test_bounded_cache_memoises_and_evicts(tmp_path):
    embedder = StaticEmbedder(_write_model(tmp_path), cache_size=2)
    first = embedder.embed("memory")
    assert embedder.embed("memory") is first
    embedder.embed("invoice")
    embedder.embed("total")
    assert len(embedder._cache) == 2
    with pytest.raises(ValueError, match="cache_size"):
        StaticEmbedder(tmp_path, cache_size=-1)


def test_rejects_duplicate_json_keys_and_bool_offsets(tmp_path):
    _write_model(tmp_path)
    (tmp_path / "tokenizer.json").write_text(
        '{"model":{"vocab":{"[UNK]":1,"[UNK]":2}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="tokenizer"):
        StaticEmbedder(tmp_path)
    _write_model(tmp_path)
    raw = (tmp_path / "model.safetensors").read_bytes()
    header_len = struct.unpack("<Q", raw[:8])[0]
    header = json.loads(raw[8:8 + header_len])
    header["embeddings"]["data_offsets"] = [False, header["embeddings"]["data_offsets"][1]]
    encoded = json.dumps(header).encode()
    (tmp_path / "model.safetensors").write_bytes(
        struct.pack("<Q", len(encoded)) + encoded + raw[8 + header_len:])
    with pytest.raises(ValueError, match="data_offsets"):
        StaticEmbedder(tmp_path)
