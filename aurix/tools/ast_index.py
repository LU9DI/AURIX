"""Read-only Python AST index: symbols, imports, calls, module graph.

Backlog origin: research/cpu-only-agent/README.md, specified next step 1 —
evaluate PR #8 (REA-Symbolic) as the structural tool for the structured
provider, ranking by graph instead of only lexically. Merging PR #8 is not
authorised in this window and nothing is copied from it; this is an
independent, minimal AST index inside the current codebase, exposed as a
read-only agent tool so structure (definitions, import edges, cycles,
ambiguous symbols) is available without a model.

Limits, stated plainly: Python only, static AST only — no types, no dynamic
imports, no runtime semantics. Workspace traversal reuses the workspace
policy (ignored/sensitive paths are never read).
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from aurix.tools.workspace import list_files, read_text

_MAX_FILES = 500
_MAX_SYMBOLS_PER_FILE = 500
# In-process parse cache keyed by (path, mtime_ns, size): repeated queries
# over an unchanged workspace skip re-parsing; any edit invalidates its own
# entry. Bounded; not persisted, so it can never serve stale cross-run data.
_PARSE_CACHE: dict[tuple[str, int, int], dict[str, Any]] = {}
_MAX_CACHE_ENTRIES = 1000


def index_python_source(source: str) -> dict[str, Any]:
    """Extract symbols/imports/calls from one Python source string."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {"symbols": [], "imports": [], "calls": [], "parse_error": str(exc)}
    symbols: list[dict[str, Any]] = []
    imports: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []

    def visit(node: ast.AST, scope: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                kind = (
                    "class"
                    if isinstance(child, ast.ClassDef)
                    else ("method" if scope else "function")
                )
                qualified = f"{scope}.{child.name}" if scope else child.name
                symbols.append({"name": qualified, "kind": kind, "line": child.lineno})
                visit(child, qualified)
            elif isinstance(child, ast.Assign) and not scope:
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        symbols.append(
                            {"name": target.id, "kind": "assignment", "line": child.lineno}
                        )
                visit(child, scope)
            elif isinstance(child, ast.Import):
                for alias in child.names:
                    imports.append(
                        {"module": alias.name, "names": [], "line": child.lineno, "level": 0}
                    )
            elif isinstance(child, ast.ImportFrom):
                imports.append(
                    {
                        "module": child.module or "",
                        "names": [alias.name for alias in child.names],
                        "line": child.lineno,
                        "level": child.level,
                    }
                )
            elif isinstance(child, ast.Call):
                func = child.func
                if isinstance(func, ast.Name):
                    calls.append({"name": func.id, "line": child.lineno})
                elif isinstance(func, ast.Attribute):
                    calls.append({"name": func.attr, "line": child.lineno})
                visit(child, scope)
            else:
                visit(child, scope)

    visit(tree, "")
    return {
        "symbols": symbols[:_MAX_SYMBOLS_PER_FILE],
        "imports": imports,
        "calls": calls,
        "parse_error": None,
    }


def _module_name(relative_path: str) -> str:
    path = relative_path.removesuffix(".py")
    if path.endswith("/__init__"):
        path = path[: -len("/__init__")]
    return path.replace("/", ".")


def _find_cycles(edges: dict[str, list[str]]) -> list[list[str]]:
    """Deterministic cycle detection over the internal import graph."""
    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    state: dict[str, int] = {}  # 0 unvisited implicit, 1 in stack, 2 done
    stack: list[str] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for neighbour in edges.get(node, []):
            if state.get(neighbour, 0) == 1:
                cycle = stack[stack.index(neighbour) :] + [neighbour]
                key = tuple(sorted(set(cycle)))
                if key not in seen_cycles:
                    seen_cycles.add(key)
                    cycles.append(cycle)
            elif state.get(neighbour, 0) == 0:
                dfs(neighbour)
        stack.pop()
        state[node] = 2

    for node in sorted(edges):
        if state.get(node, 0) == 0:
            dfs(node)
    return cycles


def index_workspace_python(
    workspace: str | Path, *, limit: int = 200, query: str | None = None
) -> dict[str, Any]:
    """Index workspace Python files; optionally filter symbols by ``query``."""
    root = Path(workspace).expanduser().resolve(strict=True)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_FILES:
        raise ValueError(f"limit must be an integer between 1 and {_MAX_FILES}")
    if query is not None and (not isinstance(query, str) or len(query) > 200):
        raise ValueError("query must be a string of at most 200 characters")
    # Suffix-filtered listing: limit counts Python files, not all entries,
    # so a workspace with >1000 non-Python entries no longer truncates the
    # index before reaching later .py files.
    paths = list_files(root, ".", limit=limit, suffix=".py")
    modules: dict[str, dict[str, Any]] = {}
    symbol_locations: dict[str, list[str]] = {}
    cache_hits = 0
    cache_misses = 0
    for relative in paths:
        try:
            stat = (root / relative).stat()
        except OSError:
            continue
        key = (str(root / relative), stat.st_mtime_ns, stat.st_size)
        index = _PARSE_CACHE.get(key)
        if index is not None:
            cache_hits += 1
        else:
            cache_misses += 1
            try:
                source = read_text(root, relative, max_chars=200_000)
            except (OSError, ValueError, PermissionError):
                continue
            index = index_python_source(source)
            if len(_PARSE_CACHE) >= _MAX_CACHE_ENTRIES:
                _PARSE_CACHE.clear()
            _PARSE_CACHE[key] = index
        module = _module_name(relative)
        modules[module] = {"path": relative, **index}
        for symbol in index["symbols"]:
            if "." not in symbol["name"]:
                symbol_locations.setdefault(symbol["name"], []).append(
                    f"{relative}:{symbol['line']}"
                )
    edges: dict[str, list[str]] = {}
    for module, index in modules.items():
        targets: set[str] = set()
        for imp in index["imports"]:
            target = imp["module"]
            if imp["level"]:
                package = module.rsplit(".", imp["level"])[0] if "." in module else ""
                target = f"{package}.{target}".strip(".")
            # `from pkg import b` edges to pkg.b when that module exists;
            # otherwise resolve the longest internal prefix (a.b.c -> a.b).
            named = [
                f"{target}.{name}".strip(".")
                for name in imp["names"]
                if f"{target}.{name}".strip(".") in modules
            ]
            if named:
                targets.update(c for c in named if c != module)
                continue
            parts = target.split(".") if target else []
            for cut in range(len(parts), 0, -1):
                candidate = ".".join(parts[:cut])
                if candidate in modules and candidate != module:
                    targets.add(candidate)
                    break
        edges[module] = sorted(targets)
    ambiguous = {
        name: sorted(locations)
        for name, locations in sorted(symbol_locations.items())
        if len(locations) > 1
    }
    result: dict[str, Any] = {
        "modules": sorted(modules),
        "edges": edges,
        "cycles": _find_cycles(edges),
        "ambiguous_symbols": ambiguous,
        "cache": {"hits": cache_hits, "misses": cache_misses},
        "parse_errors": {
            module: index["parse_error"]
            for module, index in modules.items()
            if index["parse_error"]
        },
    }
    if query:
        needle = query.casefold()
        result["matches"] = [
            {"module": module, "path": index["path"], **symbol}
            for module, index in sorted(modules.items())
            for symbol in index["symbols"]
            if needle in symbol["name"].casefold()
        ]
    return result
