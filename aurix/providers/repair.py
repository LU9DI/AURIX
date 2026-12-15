"""Bounded mutation repair for pure functions with a stated example.

Search-based program repair, deliberately narrow: when a task names a
Python file, a function, and at least one literal example
(``add(2, 3) return 5``), generate single mutations (operator,
comparison, name, constant, method, boolean, return wrapping) and, if
needed, pairs; evaluate each candidate with a safe AST interpreter
(no ``exec`` of workspace code); propose the first mutation, in a
fixed priority order, that satisfies every example while the original
fails at least one. Anything outside that envelope returns ``None``
and the caller keeps its honest ``need_context`` behaviour.

This is not general code generation and does not claim the patch is
correct beyond the stated examples: the proposal is reviewable only,
never applied, and the test suite remains the oracle.
"""

from __future__ import annotations

import ast
import copy
import difflib
import re
from typing import Any

_MAX_MUTATIONS = 80
_EXAMPLE_RE = re.compile(
    r"\b(?P<func>[A-Za-z_][A-Za-z0-9_]*)\((?P<args>[^()]*(?:\[[^\]]*\][^()]*)*)\)"
    r"\s+return\s+(?P<expected>'[^']*'|\"[^\"]*\"|\[[^\]]*\]|True|False"
    r"|-?\d+(?:\.\d+)?)"
)
_BINOPS = [ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod,
           ast.Pow]
_CMPOPS = [ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq]
_METHOD_SWAPS = {"lower": "upper", "upper": "lower", "title": "lower"}
_STR_SWAPS = ["_", "-", " ", ""]


def extract_examples(task: str) -> tuple[str, list[tuple[tuple, Any]]] | None:
    """Literal examples for one function stated in the task, or None."""
    found: dict[str, list[tuple[tuple, Any]]] = {}
    for match in _EXAMPLE_RE.finditer(task):
        try:
            args = ast.literal_eval(f"({match['args']},)")
            expected = ast.literal_eval(match["expected"])
        except (ValueError, SyntaxError):
            continue
        found.setdefault(match["func"], []).append((args, expected))
    for func, examples in found.items():
        if 1 <= len(examples) <= 4:
            return func, examples
    return None


class _EvalError(Exception):
    pass


def _eval(node: ast.AST, env: dict[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        raise _EvalError(node.id)
    if isinstance(node, (ast.List, ast.Tuple)):
        values = [_eval(elt, env) for elt in node.elts]
        return values if isinstance(node, ast.List) else tuple(values)
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, env), _eval(node.right, env)
        ops = {ast.Add: lambda: left + right, ast.Sub: lambda: left - right,
               ast.Mult: lambda: left * right, ast.Div: lambda: left / right,
               ast.FloorDiv: lambda: left // right,
               ast.Mod: lambda: left % right, ast.Pow: lambda: left ** right}
        fn = ops.get(type(node.op))
        if fn is None:
            raise _EvalError("binop")
        return fn()
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, env)
        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return +value
        if isinstance(node.op, ast.Not):
            return not value
        raise _EvalError("unary")
    if isinstance(node, ast.BoolOp):
        values = [_eval(v, env) for v in node.values]
        return all(values) if isinstance(node.op, ast.And) else any(values)
    if isinstance(node, ast.Compare):
        left = _eval(node.left, env)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, env)
            fn = {ast.Lt: lambda: left < right,
                  ast.LtE: lambda: left <= right,
                  ast.Gt: lambda: left > right,
                  ast.GtE: lambda: left >= right,
                  ast.Eq: lambda: left == right,
                  ast.NotEq: lambda: left != right,
                  ast.In: lambda: left in right,
                  ast.NotIn: lambda: left not in right,
                  }.get(type(op))
            if fn is None:
                raise _EvalError("compare")
            ok = fn()
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        branch = node.body if _eval(node.test, env) else node.orelse
        return _eval(branch, env)
    if isinstance(node, ast.Subscript):
        value = _eval(node.value, env)
        return value[_eval(node.slice, env)]
    if isinstance(node, ast.Slice):
        return slice(
            _eval(node.lower, env) if node.lower else None,
            _eval(node.upper, env) if node.upper else None,
            _eval(node.step, env) if node.step else None)
    if isinstance(node, ast.Call):
        args = [_eval(arg, env) for arg in node.args]
        if isinstance(node.func, ast.Attribute):
            obj = _eval(node.func.value, env)
            method = node.func.attr
            if method not in {"strip", "lower", "upper", "title",
                              "replace", "split", "join", "startswith",
                              "endswith"}:
                raise _EvalError(method)
            return getattr(obj, method)(*args)
        if isinstance(node.func, ast.Name) and node.func.id in {
                "len", "sum", "min", "max", "abs", "round"}:
            return {"len": len, "sum": sum, "min": min, "max": max,
                    "abs": abs, "round": round}[node.func.id](*args)
        raise _EvalError("call")
    raise _EvalError(type(node).__name__)


def _run_function(func: ast.FunctionDef, args: tuple) -> Any:
    params = [arg.arg for arg in func.args.args]
    if len(args) != len(params):
        raise _EvalError("arity")
    env = dict(zip(params, args))

    def run_block(statements: list[ast.stmt]) -> tuple[bool, Any]:
        for stmt in statements:
            if isinstance(stmt, ast.Return):
                return True, _eval(stmt.value, env) if stmt.value else None
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 \
                    and isinstance(stmt.targets[0], ast.Name):
                env[stmt.targets[0].id] = _eval(stmt.value, env)
            elif isinstance(stmt, ast.If):
                branch = stmt.body if _eval(stmt.test, env) else stmt.orelse
                done, value = run_block(branch)
                if done:
                    return True, value
            elif isinstance(stmt, ast.Expr) and isinstance(
                    stmt.value, ast.Constant):
                continue  # docstring
            else:
                raise _EvalError(type(stmt).__name__)
        return False, None

    done, value = run_block(func.body)
    if not done:
        raise _EvalError("no return")
    return value


def _passes(func: ast.FunctionDef,
            examples: list[tuple[tuple, Any]]) -> bool:
    try:
        return all(_run_function(func, args) == expected
                   for args, expected in examples)
    except Exception:
        return False


def _walk(node: ast.AST, path: tuple = ()):
    yield path, node
    for index, child in enumerate(ast.iter_child_nodes(node)):
        yield from _walk(child, path + (index,))


def _at_path(root: ast.AST, path: tuple) -> ast.AST:
    node = root
    for index in path:
        node = list(ast.iter_child_nodes(node))[index]
    return node


# Mutation: (priority, path, kind, value, description)
def _mutations(func: ast.FunctionDef) -> list[tuple]:
    names = [arg.arg for arg in func.args.args]
    for node in ast.walk(func):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) \
                and node.id not in names:
            names.append(node.id)
    out: list[tuple] = []
    for path, node in _walk(func):
        if isinstance(node, ast.BinOp):
            for op in _BINOPS:
                if not isinstance(node.op, op):
                    out.append((1, path, "binop", op,
                                f"operator -> {op.__name__}"))
        elif isinstance(node, ast.Compare):
            for i, current in enumerate(node.ops):
                for op in _CMPOPS:
                    if not isinstance(current, op):
                        out.append((2, path, "compare", (i, op),
                                    f"comparison -> {op.__name__}"))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            for name in names:
                if name != node.id:
                    out.append((3, path, "name", name,
                                f"name {node.id} -> {name}"))
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                out.append((4, path, "const", not node.value,
                            "boolean flipped"))
            elif isinstance(node.value, int):
                for delta in (1, -1):
                    out.append((4, path, "const", node.value + delta,
                                f"constant {node.value} -> "
                                f"{node.value + delta}"))
            elif isinstance(node.value, str) and node.value in _STR_SWAPS:
                for value in _STR_SWAPS:
                    if value != node.value:
                        out.append((4, path, "const", value,
                                    f"string {node.value!r} -> {value!r}"))
        elif isinstance(node, ast.Call) and isinstance(
                node.func, ast.Attribute) \
                and node.func.attr in _METHOD_SWAPS:
            out.append((5, path, "method", _METHOD_SWAPS[node.func.attr],
                        f"method {node.func.attr} -> "
                        f"{_METHOD_SWAPS[node.func.attr]}"))
        elif isinstance(node, ast.BoolOp):
            other = ast.Or if isinstance(node.op, ast.And) else ast.And
            out.append((6, path, "boolop", other,
                        f"boolean -> {other.__name__}"))
        elif isinstance(node, ast.Return) and node.value is not None:
            for method in ("lower", "upper", "strip"):
                out.append((7, path, "wrap", method,
                            f"return wrapped in .{method}()"))
    out.sort(key=lambda item: (item[0], item[1], item[4]))
    return out[:_MAX_MUTATIONS]


def _apply(func: ast.FunctionDef, mutation: tuple) -> None:
    _priority, path, kind, value, _desc = mutation
    node = _at_path(func, path)
    if kind == "binop":
        node.op = value()
    elif kind == "compare":
        node.ops[value[0]] = value[1]()
    elif kind == "name":
        node.id = value
    elif kind == "const":
        node.value = value
    elif kind == "method":
        node.func.attr = value
    elif kind == "boolop":
        node.op = value()
    elif kind == "wrap":
        node.value = ast.Call(
            func=ast.Attribute(value=node.value, attr=value, ctx=ast.Load()),
            args=[], keywords=[])


def find_repair(source: str, func_name: str,
                examples: list[tuple[tuple, Any]]) -> dict | None:
    """First bounded mutation satisfying all examples, or None."""
    if len(source) > 20000 or not examples:
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    func = next((node for node in tree.body
                 if isinstance(node, ast.FunctionDef)
                 and node.name == func_name), None)
    if func is None or (func.end_lineno or 0) - func.lineno > 200:
        return None
    if _passes(func, examples):
        return None  # original already satisfies: nothing to repair
    mutations = _mutations(func)
    satisfying: list[tuple[tuple, ...]] = []
    for mutation in mutations:
        candidate = copy.deepcopy(func)
        _apply(candidate, mutation)
        if _passes(candidate, examples):
            satisfying.append((mutation,))
    chosen = satisfying[0] if satisfying else None
    if chosen is None:
        for i, first in enumerate(mutations):
            for second in mutations[i + 1:]:
                if first[1] == second[1]:
                    continue
                candidate = copy.deepcopy(func)
                _apply(candidate, first)
                _apply(candidate, second)
                if _passes(candidate, examples):
                    satisfying.append((first, second))
            if satisfying:
                break
        chosen = satisfying[0] if satisfying else None
    if chosen is None:
        return None
    candidate = copy.deepcopy(func)
    for mutation in chosen:
        _apply(candidate, mutation)
    lines = source.splitlines(keepends=True)
    new_lines = (lines[:func.lineno - 1]
                 + [ast.unparse(candidate) + "\n"]
                 + lines[func.end_lineno:])
    return {
        "new_source": "".join(new_lines),
        "description": "; ".join(m[4] for m in chosen),
        "candidates": len(satisfying),
        "mutations_tried": len(mutations),
    }


def unified_diff(path: str, old: str, new: str) -> str:
    return "".join(difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile=f"a/{path}", tofile=f"b/{path}"))
