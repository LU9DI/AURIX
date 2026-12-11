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
2. **Slot values** are recalled from the target itself first — parameters
   and names in scope order, then the target's own literals — plus corpus
   literals ranked by frequency. The top-k recall is bounded and
   deterministic, never sampled. (Alphabetical recall was measured to crowd
   short, frequent literals such as ``' '``/``'-'`` out of the pool when the
   corpus is a real repository.)
3. **Candidates** replace exactly one target line with an instantiated mold
   of the same statement kind (same indentation). Molds are ranked per line
   by structural similarity — token edit distance between the mold shape
   and the target line (slots match same-typed tokens for free), then
   IDF-weighted literal overlap and corpus frequency — and the search
   interleaves lines, mold ranks and slot
   combinations best-first, so one already-correct line cannot exhaust the
   budget before the defective line is reached (the measured real-corpus
   failure this ordering fixes). Syntactically invalid instantiations are
   skipped without consuming oracle budget. Every remaining candidate is
   run against the instance's oracle tests in a disposable directory. Only
   a candidate that passes becomes a proposal; the rest are counted and
   discarded. If the baseline already passes, no search happens at all.

This generates single-line repairs only. It does not plan, does not invent
structure absent from the corpus, and a passing candidate is a proposal for
review, not an applied change.
"""

from __future__ import annotations

import ast
import heapq
import itertools
import keyword
import math
import re
import subprocess
import sys
import tempfile
from collections import Counter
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
_MAX_MOLDS_PER_LINE = 256  # bounds stream memory; rank beyond this is unreachable
# within the candidate budget unless nearly every earlier candidate is invalid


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
    """Slot values prioritised by target scope, then corpus frequency.

    Names and literals come from the AST, so docstring words never pollute
    the recall pools. Order is the priority: target parameters and in-scope
    names in source order (defined function/class names last), the target's
    own literals in source order, then corpus literals by descending
    frequency (shorter, then lexicographic, as deterministic tie-breaks).
    """

    def literals(source: str) -> tuple[list[str], list[str]]:
        strings: list[str] = []
        numbers: list[str] = []
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return strings, numbers
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }
        constants = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and id(node) not in docstrings
        ]
        for node in sorted(constants, key=lambda n: (n.lineno, n.col_offset)):
            if isinstance(node.value, str):
                strings.append(repr(node.value))
            elif isinstance(node.value, (int, float)) and not isinstance(
                node.value, bool
            ):
                numbers.append(repr(node.value))
        return strings, numbers

    def ordered_unique(values: Sequence[str]) -> list[str]:
        seen: dict[str, None] = {}
        for value in values:
            seen.setdefault(value)
        return list(seen)

    scope_names: list[str] = []
    defined_names: list[str] = []
    try:
        target_tree = ast.parse(target)
    except SyntaxError:
        target_tree = None
    if target_tree is not None:
        positioned: list[tuple[int, int, str, bool]] = []
        for node in ast.walk(target_tree):
            if isinstance(node, ast.arg):
                positioned.append((node.lineno, node.col_offset, node.arg, False))
            elif isinstance(node, ast.Name):
                positioned.append((node.lineno, node.col_offset, node.id, False))
            elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                positioned.append((node.lineno, node.col_offset, node.name, True))
        for _, _, name, is_defined in sorted(positioned):
            (defined_names if is_defined else scope_names).append(name)
    names = ordered_unique(scope_names) + [
        name for name in ordered_unique(defined_names) if name not in scope_names
    ]

    target_strings, target_numbers = literals(target)
    corpus_strings: Counter[str] = Counter()
    corpus_numbers: Counter[str] = Counter()
    for source in corpus:
        strings, numbers = literals(source)
        corpus_strings.update(strings)
        corpus_numbers.update(numbers)

    def pool(own: list[str], frequent: Counter[str]) -> list[str]:
        ranked = sorted(
            frequent, key=lambda v: (-frequent[v], len(v), v)
        )
        return ordered_unique(own + ranked)[:_MAX_VALUES_PER_TYPE]

    return {
        "name": names[:_MAX_VALUES_PER_TYPE],
        "string": pool(ordered_unique(target_strings), corpus_strings),
        "number": pool(ordered_unique(target_numbers), corpus_numbers),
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


def _typed_tokens(text: str) -> list[tuple[str, str]]:
    """Tokenise a line keeping the slot-type classification of each token."""
    tokens: list[tuple[str, str]] = []
    pos = 0
    for match in _TOKEN.finditer(text):
        for char in text[pos : match.start()]:
            if not char.isspace():
                tokens.append(("literal", char))
        kind = str(match.lastgroup)
        if kind == "name" and keyword.iskeyword(match.group()):
            kind = "keyword"
        tokens.append((kind, match.group()))
        pos = match.end()
    for char in text[pos:]:
        if not char.isspace():
            tokens.append(("literal", char))
    return tokens


def _mold_tokens(mold: Mold) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    for part in mold.parts:
        if part.startswith("{"):
            tokens.append(("slot", part[1:-1]))
        else:
            tokens.extend(_typed_tokens(part))
    return tokens


def _structural_distance(mold: Mold, target_tokens: Sequence[tuple[str, str]]) -> int:
    """Token edit distance between a mold's shape and the target line.

    A slot matches a target token of the same type for free; literal tokens
    must match exactly. This ranks a same-shape mold (``return {name} +
    {name}`` for ``return a - b``: one operator substitution) above molds
    that merely share frequent literal tokens but have a different
    structure — the measured real-corpus ranking failure.
    """
    mold_tokens = _mold_tokens(mold)
    previous = list(range(len(target_tokens) + 1))
    for i, (mold_kind, mold_text) in enumerate(mold_tokens, start=1):
        current = [i]
        for j, (target_kind, target_text) in enumerate(target_tokens, start=1):
            if mold_kind == "slot":
                substitution = 0 if target_kind == mold_text else 1
            else:
                substitution = 0 if mold_text == target_text else 1
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + substitution)
            )
        previous = current
    return previous[-1]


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
        "candidates_skipped_invalid": 0,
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

    # Corpus frequency is a structural prior: common line shapes are more
    # plausible repairs than one-off shapes with the same literal overlap.
    frequencies: Counter[Mold] = Counter()
    for source in corpus:
        for corpus_line in source.splitlines():
            mold = extract_mold(corpus_line)
            if mold is not None:
                frequencies[mold] += 1
    # IDF weights: sharing a rare attribute/keyword with the target line is
    # stronger structural evidence than sharing "(" or ".".
    document_frequency: Counter[str] = Counter()
    for mold in molds:
        document_frequency.update(mold.literal_tokens)
    total_molds = max(len(molds), 1)

    def token_weight(token: str) -> float:
        return math.log((total_molds + 1) / (document_frequency[token] + 1)) + 1.0

    def statement_kind(text: str) -> str:
        head = text.strip().split(" ")[0].rstrip(":") if text.strip() else ""
        return head if keyword.iskeyword(head) else "expr"

    def mold_kind(mold: Mold) -> str:
        # A mold starting with a slot is an assignment/expression shape; it
        # must not replace a keyword-headed line (and vice versa).
        first = mold.parts[0].strip() if mold.parts else ""
        if not first:
            return "expr"
        return statement_kind(first)

    # Search return lines first (most single-line repairs live there), then
    # assignments, then the rest; original order within each group. This is
    # only a tie-break now: the interleaving below bounds how much budget
    # any single line can consume before other lines are searched.
    def line_priority(index: int, text: str) -> tuple[int, int]:
        stripped = text.strip()
        if stripped.startswith("return"):
            return (0, index)
        if "=" in stripped and not stripped.startswith(("if", "while", "for")):
            return (1, index)
        return (2, index)

    # One stream per (eligible line, ranked mold). The heap merges streams
    # best-first by (mold rank + combination index): the best mold is tried
    # on every line, and its first combinations everywhere, before worse
    # molds or deeper combinations consume the budget.
    streams: list[dict[str, Any]] = []
    for line_index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(
            ('"""', "'''", "#", "def ", "class ", "import ", "from ")
        ):
            continue
        target_tokens = frozenset(re.findall(r"[A-Za-z_]\w*|[^\w\s]", line))
        typed_target = _typed_tokens(line.strip())
        kind = statement_kind(line)

        def rank_key(mold: Mold) -> tuple[int, float, int, int, tuple[str, ...]]:
            overlap = mold.literal_tokens & target_tokens
            return (
                _structural_distance(mold, typed_target),
                -sum(token_weight(token) for token in overlap),
                -frequencies[mold],
                len(mold.slot_types),
                mold.parts,
            )

        ranked = sorted(
            (
                mold
                for mold in molds
                if mold_kind(mold) == kind and mold.literal_tokens & target_tokens
            ),
            key=rank_key,
        )
        indent = line[: len(line) - len(line.lstrip())]
        for mold_rank, mold in enumerate(ranked[:_MAX_MOLDS_PER_LINE]):
            streams.append(
                {
                    "line_index": line_index,
                    "line": line,
                    "indent": indent,
                    "priority": line_priority(line_index, line),
                    "mold_rank": mold_rank,
                    "rendered": _instantiations(mold, values),
                    "next_combo": 0,
                }
            )

    heap: list[tuple[int, int, tuple[int, int], int, int]] = []

    def push(stream_id: int) -> None:
        stream = streams[stream_id]
        combo = stream["next_combo"]
        if combo < len(stream["rendered"]):
            heapq.heappush(
                heap,
                (
                    stream["mold_rank"] + combo,
                    combo,
                    stream["priority"],
                    stream["mold_rank"],
                    stream_id,
                ),
            )

    for stream_id in range(len(streams)):
        push(stream_id)

    while heap:
        _, _, _, _, stream_id = heapq.heappop(heap)
        stream = streams[stream_id]
        combo = stream["next_combo"]
        stream["next_combo"] += 1
        push(stream_id)
        rendered = stream["rendered"][combo]
        candidate_line = stream["indent"] + rendered + "\n"
        if candidate_line == stream["line"]:
            continue
        line_index = stream["line_index"]
        candidate = "".join(
            lines[:line_index] + [candidate_line] + lines[line_index + 1 :]
        )
        if candidate in tried_sources:
            continue
        tried_sources.add(candidate)
        try:
            ast.parse(candidate)
        except SyntaxError:
            # Line fragments from a real corpus instantiate to invalid
            # syntax; they are not oracle executions and must not consume
            # the candidate budget.
            result["candidates_skipped_invalid"] += 1
            continue
        if result["candidates_tried"] >= max_candidates:
            result["status"] = "budget_exhausted"
            return result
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
