import json
import sys

from aurix.cli import main
from aurix.memory import create_memory


def test_memory_factory_defaults_to_workspace_scoped_sqlite(tmp_path, monkeypatch):
    monkeypatch.delenv("AURIX_MEMORY_BACKEND", raising=False)
    monkeypatch.delenv("AURIX_MEMORY_PATH", raising=False)
    store = create_memory(workspace=tmp_path)
    record_id = store.add("repo:demo", "remember the auth regression")
    assert record_id == 1
    assert (tmp_path / ".aurix" / "memory.db").is_file()


def test_memory_factory_rejects_unknown_backend(tmp_path):
    import pytest

    with pytest.raises(ValueError, match="memory backend"):
        create_memory("unknown", workspace=tmp_path)


def test_cli_add_and_search_memory_are_scope_isolated(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AURIX_MEMORY_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "aurix",
            "--workspace",
            str(tmp_path),
            "--memory-add",
            "authentication regression",
            "--memory-scope",
            "repo:one",
            "--json",
        ],
    )
    main()
    added = json.loads(capsys.readouterr().out)
    assert added["status"] == "stored"
    assert added["scope"] == "repo:one"

    store = create_memory("sqlite", workspace=tmp_path)
    store.add("repo:two", "authentication regression in other repository")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "aurix",
            "--workspace",
            str(tmp_path),
            "--memory-search",
            "authentication",
            "--memory-scope",
            "repo:one",
            "--json",
        ],
    )
    main()
    searched = json.loads(capsys.readouterr().out)
    assert searched["count"] == 1
    assert searched["records"][0]["scope"] == "repo:one"
    assert searched["records"][0]["content"] == "authentication regression"


def _write_tiny_static_model(directory):
    import struct

    vocab = {
        "[PAD]": 0,
        "[UNK]": 1,
        "memory": 2,
        "records": 3,
        "expire": 4,
        "stale": 5,
        "invoice": 6,
        "total": 7,
    }
    rows = [
        [0.0, 0.0],
        [0.1, 0.1],
        [1.0, 0.0],
        [0.9, 0.1],
        [1.0, 0.2],
        [1.0, 0.1],
        [0.0, 1.0],
        [0.1, 1.0],
    ]
    data = b"".join(struct.pack("<2f", *row) for row in rows)
    header = json.dumps(
        {"embeddings": {"dtype": "F32", "shape": [len(rows), 2], "data_offsets": [0, len(data)]}}
    ).encode()
    directory.mkdir()
    (directory / "model.safetensors").write_bytes(struct.pack("<Q", len(header)) + header + data)
    (directory / "tokenizer.json").write_text(
        json.dumps({"model": {"type": "WordPiece", "vocab": vocab}}), encoding="utf-8"
    )
    return directory


def test_cli_memory_search_static_embedder_opt_in_zero_shared_tokens(tmp_path, monkeypatch, capsys):
    # "stale" shares no token with the relevant record: lexical search is
    # blind to it, the operator-supplied static table is not.
    monkeypatch.setenv("AURIX_MEMORY_PATH", str(tmp_path / "memory.db"))
    store = create_memory("sqlite", workspace=tmp_path)
    relevant = store.add("repo:one", "memory records expire")
    store.add("repo:one", "invoice total")
    model_dir = _write_tiny_static_model(tmp_path / "model")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "aurix",
            "--workspace",
            str(tmp_path),
            "--memory-search",
            "stale",
            "--memory-scope",
            "repo:one",
            "--memory-embedder-dir",
            str(model_dir),
            "--memory-lexical-weight",
            "0.05",
            "--json",
        ],
    )
    main()
    searched = json.loads(capsys.readouterr().out)
    assert searched["semantic_search"] is True
    assert searched["retrieval"] == "hybrid_static_embedding"
    assert searched["lexical_weight"] == 0.05
    assert searched["records"][0]["id"] == relevant
    assert searched["records"][0]["retrieval_mode"] == "hybrid"


def test_cli_memory_embedder_dir_missing_fails_without_lexical_fallback(
    tmp_path, monkeypatch, capsys
):
    import pytest

    monkeypatch.setenv("AURIX_MEMORY_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "aurix",
            "--workspace",
            str(tmp_path),
            "--memory-search",
            "stale",
            "--memory-embedder-dir",
            str(tmp_path / "no-such-model"),
            "--json",
        ],
    )
    with pytest.raises(SystemExit) as excinfo:
        main()
    assert excinfo.value.code == 2
    assert "static model file not found" in capsys.readouterr().err


def test_cli_memory_lexical_weight_requires_embedder_dir(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "aurix",
            "--workspace",
            str(tmp_path),
            "--memory-search",
            "stale",
            "--memory-lexical-weight",
            "0.05",
        ],
    )
    with pytest.raises(SystemExit) as excinfo:
        main()
    assert excinfo.value.code == 2


def test_cli_memory_min_score_lexical_opt_in_without_embedder(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AURIX_MEMORY_PATH", str(tmp_path / "memory.db"))
    store = create_memory("sqlite", workspace=tmp_path)
    store.add("repo:one", "regression in authentication login")
    store.add("repo:one", "unrelated cooking recipe notes")

    def search(*extra):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "aurix",
                "--workspace",
                str(tmp_path),
                "--memory-search",
                "authentication regression",
                "--memory-scope",
                "repo:one",
                "--json",
                *extra,
            ],
        )
        main()
        return json.loads(capsys.readouterr().out)

    uncut = search()
    assert uncut["retrieval"] == "lexical_overlap"
    assert uncut["min_score"] == 0.0
    assert uncut["count"] >= 1
    cut = search("--memory-min-score", "0.3")
    assert cut["min_score"] == 0.3
    assert cut["count"] == 1
    assert "authentication" in cut["records"][0]["content"]
    assert search("--memory-min-score", "1.25")["count"] == 0


def test_cli_output_write_refuses_symlink(tmp_path):
    import pytest

    from aurix.cli import _write_output_text

    target = tmp_path / "target.txt"
    target.write_text("keep", encoding="utf-8")
    link = tmp_path / "out.txt"
    link.symlink_to(target)
    with pytest.raises(OSError):
        _write_output_text(link, "overwrite")
    assert target.read_text(encoding="utf-8") == "keep"
    _write_output_text(tmp_path / "plain.txt", "ok")
    assert (tmp_path / "plain.txt").read_text(encoding="utf-8") == "ok"
