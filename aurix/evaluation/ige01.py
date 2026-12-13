"""AURIX-IGE-01 minimal protocol: one verified skill, measured transfer.

Backlog origin: research/cpu-only-agent/README.md, specified next step 2 —
"Executar AURIX-IGE-01 (PR #19) em escala mínima: uma habilidade verificada,
transferência medida em instâncias inéditas" (PR #19 itself is documentation
only and is not copied here; this is an independent minimal execution).

Protocol, deliberately strict so a "skill" cannot be claimed from one success:

1. Acquisition: the skill transform is applied to one instance whose oracle
   tests fail on the original source. The skill is *verified* only if the
   transformed source passes those tests. A baseline that already passes
   proves nothing and does not verify the skill.
2. Promotion gate: if acquisition does not verify, transfer instances are
   not run at all — an unverified skill is never exercised as if trusted.
3. Transfer: verified skills are measured on unseen instances. "Unseen" is
   enforced, not asserted: every transfer instance must have a distinct
   content digest from the acquisition instance and from each other, so the
   acquisition instance cannot be replayed to inflate the rate. Each
   transfer instance is measured before and after the transform, including
   negative controls where the correct behaviour is to change nothing.

Instances are single-module Python sources with pytest oracle tests, run in
a disposable temporary directory with a bounded timeout. This executes the
supplied tests, so explicit confirmation is required, matching the other
evaluation harnesses. It is not a sandbox.
"""

from __future__ import annotations

import ast
import hashlib
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aurix import __version__

_MAX_TRANSFER = 50
_MAX_SOURCE_BYTES = 200_000


@dataclass(frozen=True)
class SkillInstance:
    """One oracle instance: a module source plus its pytest tests."""

    instance_id: str
    module_name: str
    source: str
    test_source: str

    @property
    def digest(self) -> str:
        payload = f"{self.module_name}\0{self.source}\0{self.test_source}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Skill:
    """A deterministic source transform claimed as a reusable skill.

    ``transform`` returns the rewritten source, or ``None`` when the skill
    does not apply. Returning the input unchanged is treated as not applied.
    """

    name: str
    description: str
    transform: Callable[[str], str | None]


def _validate_instance(instance: SkillInstance) -> None:
    if not isinstance(instance.instance_id, str) or not instance.instance_id.strip():
        raise ValueError("instance_id must be a non-empty string")
    if not instance.module_name.isidentifier():
        raise ValueError(f"Instance {instance.instance_id}: module_name must be an identifier")
    for label, text in (("source", instance.source), ("test_source", instance.test_source)):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Instance {instance.instance_id}: {label} must be non-empty")
        if len(text.encode("utf-8")) > _MAX_SOURCE_BYTES:
            raise ValueError(f"Instance {instance.instance_id}: {label} exceeds size limit")


def _run_oracle(instance: SkillInstance, source: str, timeout_seconds: int) -> bool:
    """Run the instance tests against ``source`` in a disposable directory."""
    with tempfile.TemporaryDirectory(prefix="aurix-ige01-") as tmp:
        root = Path(tmp)
        (root / f"{instance.module_name}.py").write_text(source, encoding="utf-8")
        (root / f"test_{instance.module_name}.py").write_text(
            instance.test_source, encoding="utf-8"
        )
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                 f"test_{instance.module_name}.py"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return False
        return completed.returncode == 0


def _measure(skill: Skill, instance: SkillInstance, timeout_seconds: int) -> dict[str, Any]:
    baseline_passed = _run_oracle(instance, instance.source, timeout_seconds)
    candidate = skill.transform(instance.source)
    applied = candidate is not None and candidate != instance.source
    candidate_passed = (
        _run_oracle(instance, candidate, timeout_seconds) if applied else baseline_passed
    )
    if not applied:
        status = "not_applied"
    elif candidate_passed and not baseline_passed:
        status = "fixed"
    elif candidate_passed and baseline_passed:
        status = "already_passing"
    elif baseline_passed:
        status = "regressed"
    else:
        status = "still_failing"
    return {
        "instance_id": instance.instance_id,
        "digest": instance.digest,
        "baseline_passed": baseline_passed,
        "applied": applied,
        "candidate_passed": candidate_passed,
        "status": status,
    }


def run_ige01(
    skill: Skill,
    acquisition: SkillInstance,
    transfer: Sequence[SkillInstance],
    *,
    confirm: bool = False,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    """Execute the minimal IGE-01 protocol for one skill. See module docstring."""
    if not confirm:
        raise PermissionError(
            "Explicit confirmation is required to run IGE-01 because it "
            "executes the supplied oracle tests"
        )
    if not isinstance(skill.name, str) or not skill.name.strip() or not callable(skill.transform):
        raise ValueError("Skill requires a non-empty name and a callable transform")
    if not transfer or len(transfer) > _MAX_TRANSFER:
        raise ValueError(f"IGE-01 requires 1-{_MAX_TRANSFER} transfer instances")
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not 1 <= timeout_seconds <= 300
    ):
        raise ValueError("timeout_seconds must be an integer between 1 and 300")
    _validate_instance(acquisition)
    seen_ids = {acquisition.instance_id}
    seen_digests = {acquisition.digest}
    for instance in transfer:
        _validate_instance(instance)
        if instance.instance_id in seen_ids:
            raise ValueError(f"Duplicate instance id: {instance.instance_id}")
        seen_ids.add(instance.instance_id)
        if instance.digest in seen_digests:
            raise ValueError(
                f"Transfer instance {instance.instance_id} is not unseen: "
                "its digest duplicates the acquisition or another transfer instance"
            )
        seen_digests.add(instance.digest)

    started = time.perf_counter()
    acquisition_result = _measure(skill, acquisition, timeout_seconds)
    verified = acquisition_result["status"] == "fixed"
    transfer_results = (
        [_measure(skill, instance, timeout_seconds) for instance in transfer]
        if verified
        else []
    )
    fixed = sum(1 for r in transfer_results if r["status"] == "fixed")
    regressed = sum(1 for r in transfer_results if r["status"] == "regressed")
    return {
        "protocol": "AURIX-IGE-01-minimal",
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "skill": {"name": skill.name, "description": skill.description},
        "verified": verified,
        "acquisition": acquisition_result,
        "transfer": transfer_results,
        "transfer_summary": {
            "instances": len(transfer_results),
            "fixed": fixed,
            "regressed": regressed,
            "candidate_passed": sum(1 for r in transfer_results if r["candidate_passed"]),
            "baseline_passed": sum(1 for r in transfer_results if r["baseline_passed"]),
        },
        "duration_seconds": round(time.perf_counter() - started, 3),
        "limitations": [
            "One skill and a handful of instances: a transfer count, not a "
            "generalisation rate for arbitrary code.",
            "Oracle tests are supplied with the instances; passing them is "
            "the only correctness criterion.",
            "Transforms are deterministic source rewrites; no model is involved.",
        ],
    }


# --- The one concrete skill exercised at minimal scale -----------------------
#
# Intent/operator mismatch: a function whose docstring declares an arithmetic
# intent ("sum", "difference", "product") but whose single returned binary
# operation uses a different operator. The skill rewrites only the operator,
# located via AST node positions, and abstains (None) on anything ambiguous:
# no docstring intent, multiple returns, non-binary return, or an operator
# that already matches the intent. Abstention is what makes negative
# controls pass unchanged instead of being "fixed" into regressions.

_INTENT_OPERATORS: dict[str, tuple[type[ast.operator], str]] = {
    "sum": (ast.Add, "+"),
    "difference": (ast.Sub, "-"),
    "product": (ast.Mult, "*"),
}
_ARITHMETIC = (ast.Add, ast.Sub, ast.Mult, ast.Div)


# Negation scope ends at a clause boundary: in "not the sum, return the
# product" (or "...but the product") only "sum" is negated.
# Contractions negate too: "doesn't/isn't/don’t return the sum" declares
# no sum intent (straight or curly apostrophe), and so does "cannot".
# Exclusion negates too: "anything except the sum" / "rather than
# the sum" declare no sum intent, as do "anything but", "other than",
# "instead of", "in place of" and "as opposed to" before the intent.
_NEGATION = re.compile(
    r"(?:\b(?:not|never|no|without|cannot|except|excluding)\b"
    r"|\b(?:rather than|anything but|other than|instead of"
    r"|in place of|as opposed to)\b|\b\w+n['\u2019]t\b)"
    r"(?:(?!\bbut\b)[^.;:,]){0,24}$"
)


def _declared(docstring: str, phrase: str) -> bool:
    """True if phrase occurs whole-word and not negated ("not the sum").

    Phrases that themselves start with a negation ("no more than",
    "not equal to") are intents, not negations of one -- unless another
    negation precedes them ("never not equal to" declares no intent).
    """
    for match in re.finditer(rf"\b{re.escape(phrase)}\b", docstring):
        if not _NEGATION.search(docstring[: match.start()]):
            return True
    return False


def _own_returns(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.Return]:
    """Returns belonging to function itself, not a nested scope.

    The outer docstring declares nothing about a nested function's
    return; counting it via ast.walk rewrote inner code the intent
    never described.
    """
    returns: list[ast.Return] = []
    stack: list[ast.AST] = list(function.body)
    while stack:
        node = stack.pop()
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue
        if isinstance(node, ast.Return):
            returns.append(node)
        stack.extend(ast.iter_child_nodes(node))
    return returns


def _arith_intents(docstring: str) -> list[str]:
    """Whole-word arithmetic intents; "summary"/"production" declare none."""
    return [w for w in _INTENT_OPERATORS if _declared(docstring, w)]


def repair_intent_operator_mismatch(source: str) -> str | None:
    """Rewrite a returned operator that contradicts the docstring intent."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(functions) != 1:
        return None
    function = functions[0]
    docstring = (ast.get_docstring(function) or "").lower()
    intents = _arith_intents(docstring)
    if len(intents) != 1:
        return None
    expected_type, expected_symbol = _INTENT_OPERATORS[intents[0]]
    returns = _own_returns(function)
    if len(returns) != 1 or not isinstance(returns[0].value, ast.BinOp):
        return None
    binop = returns[0].value
    if isinstance(binop.op, expected_type) or not isinstance(binop.op, _ARITHMETIC):
        return None
    # Replace only the operator token between the operands, preserving the
    # rest of the source byte-for-byte.
    lines = source.splitlines(keepends=True)
    left_end_line = binop.left.end_lineno
    if left_end_line is None or binop.right.lineno != left_end_line:
        return None
    line = lines[left_end_line - 1]
    # AST column offsets are UTF-8 byte offsets; slice bytes, not str,
    # so a non-ASCII identifier (e.g. "alpha" with a Greek letter) does
    # not shift the operator span and force abstention.
    raw = line.encode("utf-8")
    segment = raw[binop.left.end_col_offset : binop.right.col_offset].decode("utf-8")
    stripped = segment.strip()
    if stripped not in {"+", "-", "*", "/"}:
        return None
    offset = segment.index(stripped)
    start = binop.left.end_col_offset + len(segment[:offset].encode("utf-8"))
    end = start + len(stripped.encode("utf-8"))
    lines[left_end_line - 1] = (
        raw[:start] + expected_symbol.encode("utf-8") + raw[end:]
    ).decode("utf-8")
    return "".join(lines)


INTENT_OPERATOR_SKILL = Skill(
    name="repair-intent-operator-mismatch",
    description=(
        "Rewrite a single returned arithmetic operator that contradicts the "
        "function docstring intent (sum/difference/product); abstain otherwise."
    ),
    transform=repair_intent_operator_mismatch,
)


# --- Second skill: intent/comparison mismatch -------------------------------
#
# Same protocol, second deterministic skill (the recorded next step was
# "more than one skill"): a function whose docstring declares exactly one
# comparison intent ("at most", "at least", "less than", ...) but whose
# single returned comparison uses a different operator. Only the operator
# token is rewritten; anything ambiguous abstains: zero or multiple intent
# phrases, multiple returns, chained comparisons, non-comparison return, or
# an operator that already matches. Longest phrases win and matched spans
# are masked, so "less than or equal to" is one intent (<=), not two, and
# "not equal to" is !=, not ==.

_COMPARISON_INTENTS: tuple[tuple[str, type[ast.cmpop], str], ...] = (
    ("less than or equal to", ast.LtE, "<="),
    ("greater than or equal to", ast.GtE, ">="),
    ("not equal to", ast.NotEq, "!="),
    ("strictly less than", ast.Lt, "<"),
    ("strictly greater than", ast.Gt, ">"),
    ("no more than", ast.LtE, "<="),
    ("no less than", ast.GtE, ">="),
    ("at most", ast.LtE, "<="),
    ("at least", ast.GtE, ">="),
    ("less than", ast.Lt, "<"),
    ("greater than", ast.Gt, ">"),
    ("equal to", ast.Eq, "=="),
)
_COMPARISON_SYMBOLS = {"<", "<=", ">", ">=", "==", "!="}


def _comparison_intent(docstring: str) -> tuple[type[ast.cmpop], str] | None:
    """Return the single declared comparison intent, or None if not exactly one.

    Phrases need word boundaries: "format least" declares no "at least"
    and "unequal to" declares no "equal to".
    """
    masked = list(docstring)
    found: list[tuple[type[ast.cmpop], str]] = []
    for phrase, op_type, symbol in _COMPARISON_INTENTS:
        pattern = re.compile(rf"\b{re.escape(phrase)}\b")
        start = 0
        while True:
            match = pattern.search("".join(masked), start)
            if match is None:
                break
            if _declared(docstring, phrase) and not _NEGATION.search(
                docstring[: match.start()]
            ):
                # Repeating the same intent ("at least b, at least the
                # threshold", or "less than or equal to" + "at most")
                # is one declaration, not ambiguity; only distinct
                # operators abstain.
                if (op_type, symbol) not in found:
                    found.append((op_type, symbol))
            for pos in range(match.start(), match.end()):
                masked[pos] = " "
            start = match.end()
    return found[0] if len(found) == 1 else None


def repair_intent_comparison_mismatch(source: str) -> str | None:
    """Rewrite a single returned comparison contradicting the docstring intent."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(functions) != 1:
        return None
    function = functions[0]
    intent = _comparison_intent((ast.get_docstring(function) or "").lower())
    if intent is None:
        return None
    expected_type, expected_symbol = intent
    returns = _own_returns(function)
    if len(returns) != 1 or not isinstance(returns[0].value, ast.Compare):
        return None
    compare = returns[0].value
    if len(compare.ops) != 1 or len(compare.comparators) != 1:
        return None
    if isinstance(compare.ops[0], expected_type):
        return None
    if type(compare.ops[0]) not in {op for _, op, _ in _COMPARISON_INTENTS}:
        return None
    right = compare.comparators[0]
    if compare.left.end_lineno is None or right.lineno != compare.left.end_lineno:
        return None
    lines = source.splitlines(keepends=True)
    line = lines[compare.left.end_lineno - 1]
    # AST column offsets are UTF-8 byte offsets; slice bytes, not str.
    raw = line.encode("utf-8")
    segment = raw[compare.left.end_col_offset : right.col_offset].decode("utf-8")
    stripped = segment.strip()
    if stripped not in _COMPARISON_SYMBOLS:
        return None
    offset = segment.index(stripped)
    start = compare.left.end_col_offset + len(segment[:offset].encode("utf-8"))
    end = start + len(stripped.encode("utf-8"))
    lines[compare.left.end_lineno - 1] = (
        raw[:start] + expected_symbol.encode("utf-8") + raw[end:]
    ).decode("utf-8")
    return "".join(lines)


INTENT_COMPARISON_SKILL = Skill(
    name="repair-intent-comparison-mismatch",
    description=(
        "Rewrite a single returned comparison operator that contradicts the "
        "function docstring intent (at most/at least/less than/...); "
        "abstain otherwise."
    ),
    transform=repair_intent_comparison_mismatch,
)


# --- Composition of the two skills -------------------------------------------
# Recorded open item in research/ige01/README.md ("Composição de habilidades
# ... continuam em aberto"): one function whose docstring declares BOTH an
# arithmetic intent and a comparison intent, returning a comparison whose
# left operand is a binary operation, with both operators contradicting the
# declared intents. Neither single skill can fix it alone (operator skill
# requires a bare BinOp return; comparison skill rewrites only the cmp op).
# Abstain unless both intents are declared exactly once, the shape matches,
# and both operators actually mismatch -- a half-correct function is left
# to the single skills, and a fully correct one is a negative control.

def repair_intent_composed_mismatch(source: str) -> str | None:
    """Rewrite both operators when arithmetic+comparison intents mismatch."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(functions) != 1:
        return None
    function = functions[0]
    docstring = (ast.get_docstring(function) or "").lower()
    arith = _arith_intents(docstring)
    comparison = _comparison_intent(docstring)
    if len(arith) != 1 or comparison is None:
        return None
    returns = _own_returns(function)
    if len(returns) != 1 or not isinstance(returns[0].value, ast.Compare):
        return None
    compare = returns[0].value
    if len(compare.ops) != 1 or not isinstance(compare.left, ast.BinOp):
        return None
    binop = compare.left
    arith_type, arith_symbol = _INTENT_OPERATORS[arith[0]]
    cmp_type, _cmp_symbol = comparison
    if isinstance(binop.op, arith_type) or not isinstance(binop.op, _ARITHMETIC):
        return None
    if isinstance(compare.ops[0], cmp_type):
        return None
    # Comparison first: its token span is computed on the original source;
    # the arithmetic rewrite below re-parses, so offsets stay exact.
    step = repair_intent_comparison_mismatch(source)
    if step is None:
        return None
    tree2 = ast.parse(step)
    fn2 = [n for n in tree2.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))][0]
    ret2 = _own_returns(fn2)[0]
    binop2 = ret2.value.left  # type: ignore[union-attr]
    lines = step.splitlines(keepends=True)
    left_end = binop2.left.end_lineno
    if left_end is None or binop2.right.lineno != left_end:
        return None
    raw = lines[left_end - 1].encode("utf-8")
    segment = raw[binop2.left.end_col_offset : binop2.right.col_offset].decode()
    stripped = segment.strip()
    if stripped not in {"+", "-", "*", "/"}:
        return None
    offset = segment.index(stripped)
    start = binop2.left.end_col_offset + len(segment[:offset].encode())
    end = start + len(stripped.encode())
    lines[left_end - 1] = (
        raw[:start] + arith_symbol.encode() + raw[end:]
    ).decode("utf-8")
    return "".join(lines)


INTENT_COMPOSED_SKILL = Skill(
    name="repair-intent-composed-mismatch",
    description=(
        "Compose operator+comparison skills: rewrite both operators when a "
        "returned comparison over a binary operation contradicts both the "
        "declared arithmetic and comparison intents; abstain otherwise."
    ),
    transform=repair_intent_composed_mismatch,
)
