"""Mold/slot candidate generation behind the test verifier (backlog step 4).

Backlog origin: research/cpu-only-agent/README.md, specified next step 4 —
"Geração restrita por moldes/slots (PR #11) atrás do verificador: candidato
só vira proposta se os testes passarem" (PR #11 is a stacked draft harness;
nothing is copied from it).

Mechanism, deliberately narrow and auditable:

1. **Molds** are extracted from corpus source lines: identifiers, numbers and
   string literals become typed slots; keywords, operators and punctuation
   stay literal. A mold is therefore a reusable line shape, not code copied
   verbatim with its original names.
2. **Slot values** are recalled from the target itself (identifiers in
   scope, its literals) plus corpus literals — the top-k recall is bounded
   and deterministic, never sampled.
3. **Candidates** replace exactly one target line with an instantiated mold
   (same indentation). Every candidate is run against the instance's oracle
   tests in a disposable directory. Only a candidate that passes becomes a
   proposal; the rest are counted and discarded. If the baseline already
   passes, no search happens at all.

This generates single-line repairs only. It does not plan, does not invent
structure absent from the corpus, and a passing candidate is a proposal for
review, not an applied change.
"""

from __future__ import annotations

import ast
import itertools
import keyword
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aurix.evaluation.ige01 import SkillInstance
from aurix.tools.workspace import list_files, read_text

# Candidate verification runs many times, so it uses a light subprocess
# runner (import the test module, call its plain test_* functions) instead of
# paying pytest startup per candidate. Same isolation boundary as the IGE-01
# oracle — disposable directory, bounded timeout — but pytest fixtures and
# parametrisation are not supported here; instances must use plain asserts.
_RUNNER = """
import importlib, sys, traceback
module = importlib.import_module(sys.argv[1])
failed = 0
for name in sorted(dir(module)):
    if name.startswith("test_"):
        try:
            getattr(module, name)()
        except Exception:
            traceback.print_exc()
            failed += 1
sys.exit(1 if failed else 0)
"""


def _run_oracle(instance: SkillInstance, source: str, timeout_seconds: int) -> bool:
    with tempfile.TemporaryDirectory(prefix="aurix-slotfill-") as tmp:
        root = Path(tmp)
        (root / f"{instance.module_name}.py").write_text(source, encoding="utf-8")
        (root / f"test_{instance.module_name}.py").write_text(
            instance.test_source, encoding="utf-8"
        )
        try:
            completed = subprocess.run(
                [sys.executable, "-c", _RUNNER, f"test_{instance.module_name}"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return False
        return completed.returncode == 0

_TOKEN = re.compile(
    r"""(?P<string>'[^'\n]*'|"[^"\n]*")|(?P<number>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_]\w*)"""
)
_MAX_CANDIDATES = 300
_MAX_COMBOS_PER_MOLD = 64
_MAX_VALUES_PER_TYPE = 12


@dataclass(frozen=True)
class Mold:
    """A line shape with typed slots: parts alternate literal/slot-type."""

    parts: tuple[str, ...]  # literal text or "{name}"/"{number}"/"{string}"
    slot_types: tuple[str, ...]

    @property
    def literal_tokens(self) -> frozenset[str]:
        return frozenset(
            token
            for part in self.parts
            if not part.startswith("{")
            for token in re.findall(r"[A-Za-z_]\w*|[^\w\s]", part)
        )


def extract_mold(line: str) -> Mold | None:
    """Turn one source line into a mold, or None if it has no reusable shape."""
    stripped = line.strip()
    if not stripped or stripped.startswith(("#", '"""', "'''")):
        return None
    parts: list[str] = []
    slot_types: list[str] = []
    pos = 0
    for match in _TOKEN.finditer(stripped):
        kind = match.lastgroup
        text = match.group()
        if kind == "name" and keyword.iskeyword(text):
            continue
        if kind == "name" and stripped[: match.start()].rstrip().endswith("."):
            continue  # attribute/method names are part of the mold shape
        parts.append(stripped[pos : match.start()])
        parts.append("{" + str(kind) + "}")
        slot_types.append(str(kind))
        pos = match.end()
    parts.append(stripped[pos:])
    if not slot_types:
        return None
    return Mold(parts=tuple(parts), slot_types=tuple(slot_types))


def extract_molds(sources: Sequence[str]) -> list[Mold]:
    """Unique molds from corpus sources, in first-seen (deterministic) order."""
    seen: dict[Mold, None] = {}
    for source in sources:
        for line in source.splitlines():
            mold = extract_mold(line)
            if mold is not None:
                seen.setdefault(mold)
    return list(seen)


def _recall_values(target: str, corpus: Sequence[str]) -> dict[str, list[str]]:
    """Slot values recalled from target scope/literals plus corpus literals.

    Names and literals come from the AST, so docstring words never pollute
    the recall pools.
    """
    names: set[str] = set()
    strings: set[str] = set()
    numbers: set[str] = set()

    def collect(source: str, *, include_names: bool) -> None:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }
        for node in ast.walk(tree):
            if include_names and isinstance(node, ast.Name):
                names.add(node.id)
            elif include_names and isinstance(node, ast.arg):
                names.add(node.arg)
            elif include_names and isinstance(node, ast.FunctionDef):
                names.add(node.name)
            elif isinstance(node, ast.Constant) and id(node) not in docstrings:
                if isinstance(node.value, str):
                    strings.add(repr(node.value))
                elif isinstance(node.value, (int, float)) and not isinstance(
                    node.value, bool
                ):
                    numbers.add(repr(node.value))

    collect(target, include_names=True)
    for source in corpus:
        collect(source, include_names=False)
    return {
        "name": sorted(names)[:_MAX_VALUES_PER_TYPE],
        "string": sorted(strings)[:_MAX_VALUES_PER_TYPE],
        "number": sorted(numbers)[:_MAX_VALUES_PER_TYPE],
    }


def _instantiations(
    mold: Mold, values: dict[str, list[str]], limit: int = _MAX_COMBOS_PER_MOLD
) -> list[str]:
    pools = [values.get(slot, []) for slot in mold.slot_types]
    if any(not pool for pool in pools):
        return []
    rendered: list[str] = []
    for combo in itertools.islice(itertools.product(*pools), limit):
        out: list[str] = []
        slot_index = 0
        for part in mold.parts:
            if part.startswith("{"):
                out.append(combo[slot_index])
                slot_index += 1
            else:
                out.append(part)
        rendered.append("".join(out))
    return rendered


def propose_slotfill_repair(
    instance: SkillInstance,
    corpus: Sequence[str],
    *,
    confirm: bool = False,
    timeout_seconds: int = 30,
    max_candidates: int = _MAX_CANDIDATES,
) -> dict[str, Any]:
    """Search mold/slot single-line candidates; only a verified one is proposed."""
    if not confirm:
        raise PermissionError(
            "Explicit confirmation is required for slot-fill search because "
            "it executes the instance oracle tests per candidate"
        )
    if not corpus:
        raise ValueError("Slot-fill search requires a non-empty corpus")
    if (
        isinstance(max_candidates, bool)
        or not isinstance(max_candidates, int)
        or not 1 <= max_candidates <= _MAX_CANDIDATES
    ):
        raise ValueError(f"max_candidates must be an integer between 1 and {_MAX_CANDIDATES}")

    baseline_passed = _run_oracle(instance, instance.source, timeout_seconds)
    result: dict[str, Any] = {
        "instance_id": instance.instance_id,
        "baseline_passed": baseline_passed,
        "candidates_tried": 0,
        "proposal": None,
        "proposal_line": None,
        "status": "already_passing" if baseline_passed else "no_verified_candidate",
    }
    if baseline_passed:
        return result

    molds = extract_molds(corpus)
    values = _recall_values(instance.source, corpus)
    lines = instance.source.splitlines(keepends=True)
    tried_sources: set[str] = set()
    # Search return lines first (most single-line repairs live there), then
    # assignments, then the rest; original order within each group.
    def _line_priority(item: tuple[int, str]) -> tuple[int, int]:
        index, text = item
        stripped = text.strip()
        if stripped.startswith("return"):
            return (0, index)
        if "=" in stripped and not stripped.startswith(("if", "while", "for")):
            return (1, index)
        return (2, index)

    # Phased search: few combinations per mold first across all lines/molds,
    # then expand. A large real corpus otherwise exhausts the candidate
    # budget inside the first mold's combinations.
    for combo_limit in (8, _MAX_COMBOS_PER_MOLD):
        for line_index, line in sorted(enumerate(lines), key=_line_priority):
            if not line.strip() or line.strip().startswith(
                ('"""', "'''", "#", "def ", "class ", "import ", "from ")
            ):
                continue
            indent = line[: len(line) - len(line.lstrip())]
            target_tokens = frozenset(re.findall(r"[A-Za-z_]\w*|[^\w\s]", line))
            ranked = sorted(
                molds,
                key=lambda mold: (
                    -len(mold.literal_tokens & target_tokens),
                    len(mold.slot_types),
                    mold.parts,
                ),
            )
            for mold in ranked:
                if not (mold.literal_tokens & target_tokens):
                    continue
                # Same statement kind only: a `return` mold never replaces an
                # `if` line and vice versa.
                mold_head = mold.parts[0].strip().split(" ")[0] if mold.parts else ""
                target_head = line.strip().split(" ")[0].rstrip(":")
                if mold_head and mold_head != target_head:
                    continue
                for rendered in _instantiations(mold, values, combo_limit):
                    candidate_line = indent + rendered + "\n"
                    if candidate_line == line:
                        continue
                    candidate = "".join(
                        lines[:line_index] + [candidate_line] + lines[line_index + 1 :]
                    )
                    if candidate in tried_sources:
                        continue
                    if result["candidates_tried"] >= max_candidates:
                        result["status"] = "budget_exhausted"
                        return result
                    tried_sources.add(candidate)
                    result["candidates_tried"] += 1
                    if _run_oracle(instance, candidate, timeout_seconds):
                        result["proposal"] = candidate
                        result["proposal_line"] = rendered
                        result["status"] = "verified_proposal"
                        return result
    return result


def corpus_from_workspace(
    workspace: str | Path, *, limit: int = 50, exclude: Sequence[str] = ()
) -> list[str]:
    """Corpus of Python sources from the workspace itself (history substitute).

    Traversal reuses the workspace policy (ignored/sensitive paths are never
    read). ``exclude`` drops the target file(s) so a repair cannot simply
    copy its own correct line from itself. Bounded and deterministic.
    """
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be an integer between 1 and 200")
    root = Path(workspace).expanduser().resolve(strict=True)
    excluded = set(exclude)
    corpus: list[str] = []
    for relative in list_files(root, ".", limit=1000):
        if not relative.endswith(".py") or relative in excluded:
            continue
        try:
            corpus.append(read_text(root, relative, max_chars=100_000))
        except (OSError, ValueError, PermissionError):
            continue
        if len(corpus) >= limit:
            break
    return corpus
