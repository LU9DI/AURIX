"""AST structural index (backlog step 1, independent of PR #8)."""

import json

import pytest

from aurix.agent_tools import AgentToolbox
from aurix.tools.ast_index import index_python_source, index_workspace_python

SOURCE = '''import os
from pkg import helper
from . import sibling

CONSTANT = 1

class Widget:
    def render(self):
        return helper(CONSTANT)

def build():
    return Widget().render()
'''


def test_index_python_source_symbols_imports_calls():
    index = index_python_source(SOURCE)
    symbols = {(s["name"], s["kind"]) for s in index["symbols"]}
    assert ("CONSTANT", "assignment") in symbols
    assert ("Widget", "class") in symbols
    assert ("Widget.render", "method") in symbols
    assert ("build", "function") in symbols
    imports = {(i["module"], tuple(i["names"]), i["level"]) for i in index["imports"]}
    assert ("os", (), 0) in imports
    assert ("pkg", ("helper",), 0) in imports
    assert ("", ("sibling",), 1) in imports
    call_names = {c["name"] for c in index["calls"]}
    assert {"helper", "Widget", "render"} <= call_names
    assert index["parse_error"] is None
    broken = index_python_source("def broken(:\n")
    assert broken["symbols"] == [] and broken["parse_error"]


def _write(root, relative, content):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_workspace_graph_cycles_ambiguous_and_query(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "")
    _write(tmp_path, "pkg/a.py", "from pkg import b\n\ndef shared():\n    return b.value\n")
    _write(tmp_path, "pkg/b.py", "from pkg import a\n\nvalue = 1\n\ndef shared():\n    return 2\n")
    _write(tmp_path, "main.py", "from pkg.a import shared\n\nresult = shared()\n")
    _write(tmp_path, "broken.py", "def broken(:\n")
    _write(tmp_path, ".env.py", "SECRET = 1\n")  # sensitive name pattern: skipped or not indexed as secret
    result = index_workspace_python(tmp_path, query="shared")
    assert "pkg.a" in result["modules"] and "main" in result["modules"]
    assert result["edges"]["main"] == ["pkg.a"]
    assert any(set(cycle) == {"pkg.a", "pkg.b"} for cycle in result["cycles"])
    assert len(result["ambiguous_symbols"]["shared"]) == 2
    assert {m["module"] for m in result["matches"]} == {"pkg.a", "pkg.b"}
    assert "broken" in result["parse_errors"]
    with pytest.raises(ValueError, match="limit"):
        index_workspace_python(tmp_path, limit=0)


def test_ast_index_tool_is_read_only_and_role_gated(tmp_path):
    _write(tmp_path, "mod.py", "def target():\n    return 1\n")
    toolbox = AgentToolbox(tmp_path)
    outcome = toolbox.execute("coder", "ast_index", {"query": "target"})
    payload = json.loads(outcome["result"])
    assert payload["matches"][0]["name"] == "target"
    assert "ast_index" in toolbox.catalog("architect")
    with pytest.raises(ValueError, match="Unsupported argument"):
        toolbox.execute("coder", "ast_index", {"path": "../etc"})
    with pytest.raises(PermissionError):
        toolbox.execute("unknown-role", "ast_index", {})


def test_parse_cache_hits_and_invalidates_on_edit(tmp_path):
    _write(tmp_path, "mod.py", "def alpha():\n    return 1\n")
    first = index_workspace_python(tmp_path, query="alpha")
    assert first["cache"]["misses"] >= 1
    second = index_workspace_python(tmp_path, query="alpha")
    assert second["cache"]["hits"] >= 1
    assert second["matches"][0]["name"] == "alpha"
    _write(tmp_path, "mod.py", "def beta_longer_name():\n    return 2\n")
    third = index_workspace_python(tmp_path, query="beta")
    assert third["cache"]["misses"] >= 1
    assert third["matches"][0]["name"] == "beta_longer_name"


def test_ast_index_not_truncated_by_non_python_entries(tmp_path):
    # Regression: listing capped at 1000 entries of any type before the .py
    # filter, so Python files after 1000 other entries were never indexed.
    for i in range(1005):
        _write(tmp_path, f"a{i:04d}.txt", "x")
    _write(tmp_path, "zz_target.py", "def late_target():\n    return 1\n")
    result = index_workspace_python(tmp_path, query="late_target")
    assert result["matches"][0]["module"] == "zz_target"


def test_list_files_suffix_counts_only_matches(tmp_path):
    from aurix.tools.workspace import list_files

    _write(tmp_path, "a.txt", "x")
    _write(tmp_path, "b.py", "x = 1\n")
    _write(tmp_path, "c.py", "y = 2\n")
    (tmp_path / "d.py").mkdir()
    assert list_files(tmp_path, limit=1, suffix=".py") == ["b.py"]
    assert list_files(tmp_path, suffix=".py") == ["b.py", "c.py"]
    assert "a.txt" in list_files(tmp_path)
    with pytest.raises(ValueError, match="suffix"):
        list_files(tmp_path, suffix="py")


def test_list_files_carried_relative_paths_keep_policy(tmp_path):
    """Traversal carries relative paths/verdicts; policy must not change."""
    from aurix.tools.workspace import list_files

    _write(tmp_path, "pkg/mod.py", "x = 1\n")
    _write(tmp_path, "pkg/.env", "SECRET=1\n")
    _write(tmp_path, ".GIT/config", "x\n")
    _write(tmp_path, "pkg/sub/deep.py", "y = 2\n")
    try:
        (tmp_path / "link.py").symlink_to(tmp_path / "pkg" / "mod.py")
        (tmp_path / "linkdir").symlink_to(tmp_path / "pkg", target_is_directory=True)
    except (OSError, NotImplementedError):
        pass
    listed = list_files(tmp_path, limit=100)
    assert "pkg/mod.py" in listed and "pkg/sub/deep.py" in listed
    assert "pkg/" in listed and "pkg/sub/" in listed
    assert not any(".env" in p or ".GIT" in p for p in listed)
    assert "link.py" not in listed
    assert not any(p.startswith("linkdir") for p in listed)
    # Listing from a subdirectory still reports workspace-relative paths.
    assert list_files(tmp_path, "pkg", suffix=".py") == [
        "pkg/mod.py",
        "pkg/sub/deep.py",
    ]
