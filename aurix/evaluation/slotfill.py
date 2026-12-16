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
4. **Two-mold composition** (the recorded next step after structural
   ranking): when the needed line shape is absent from the corpus as a
   whole, a donor fragment extracted from another corpus mold — an
   attribute-call segment (``.lower()``, ``.replace({string}, {string})``)
   or a binary-operator tail (`` + {name}``) — is spliced into a base mold
   (the target line's own shape or a top-ranked corpus mold), e.g.
   inserting ``.lower()`` into an existing ``.strip().replace(...)`` chain
   or appending `` + {name}`` to ``return {name}``. Composed molds compete
   in the same ranked stream and the same candidate budget, with a
   structural-distance penalty so a single corpus mold wins ties; only the
   verifier decides, exactly as for single molds. Composition is additive:
   a composed mold must retain every attribute call already present in the
   defective line (dropping ``.strip()`` to insert ``.lower()`` is a
   substitution, which single molds already cover, and measured composed
   substitutions otherwise flood the budget). The target docstring is
   treated as specification: a donor attribute it names (``lower`` in
   "lowercase") is ranked ahead of structurally equivalent fragments;
   intent only reorders candidates, the verifier still decides.
   Slot-value recall also reserves pool room for frequent single-character literals (generic
   separators), which global frequency alone crowded out on a real corpus.
5. **Equivalent-candidate deduplication** (same measured flood): the
   ranked stream reaches the same repair through several molds/fragments —
   ``lower().strip().replace(...)``, ``strip().lower().replace(...)`` and
   ``strip().replace(...).lower()`` are one candidate, as are identity
   tails (``replace(' ', ' ')``, ``* 1``, ``+ ''`` on a text chain) and a
   quote-style copy of the already-failing original line. Candidates are
   canonicalised (AST dump after semantics-preserving rewrites for builtin
   str/number values) and a canonical duplicate of an already-tried — or
   original — line is skipped without consuming oracle budget, counted as
   ``candidates_skipped_equivalent``.
6. **Type-plausible ranking** (the measured corpus-scaling bottleneck):
   composed operator tails on a str-returning chain
   (``...replace(...) / 'x'``) and non-str attributes on a str result
   (``text.strip().isoformat()``) flooded the budget as the corpus grew.
   Candidates that are statically implausible for a builtin str/bytes
   value rank after every plausible candidate. They are demoted, never
   excluded — a custom class could still define such operations, and the
   verifier remains the only judge.
7. **Spectrum fault localization** (the measured real-history bottleneck:
   0/3, budget diluted across every eligible line): before generation,
   each oracle test is run once on the baseline under ``sys.settrace``,
   recording which target lines it covers and whether it passes. Lines
   get an Ochiai suspiciousness score; a line's candidates carry a rank
   penalty proportional to ``1 - score``, so lines no failing test covers
   are searched after the lines a failing test actually executed.
   Localization only reorders — uncovered lines keep a bounded penalty,
   never exclusion, because a wrong condition can keep the defective
   line itself unexecuted — and any tracing failure falls back to the
   unlocalized ordering. With a single failing test the spectrum
   degenerates to that test's coverage, disclosed as such.
8. **Internal generation + test-literal recall** (the bottleneck the
   spectrum exposed: localization put all 300 candidates on the defective
   ``_is_ignored`` line and generation still could not express
   ``part.lower() in ...`` inside the comprehension, while the
   ``'snapshot_name'`` literal existed only in the failing test):
   composition also splices an attribute fragment after a ``{name}``
   slot inside an expression (comprehension element, call argument,
   operand), not only before/after an existing chain; literals appearing
   in the oracle tests' ``assert`` statements are recalled into the slot
   pools (bounded tail reserve, so a target with many literals
   cannot crowd them out — the known
   test-oracle setting of this benchmark, disclosed); and one-edit
   *anchored* candidates edit the original line in place — flip a
   boolean/comparison token (its own earlier tier: finite and
   donor-free), insert a no-slot donor fragment after an eligible name,
   or substitute a string literal with an assert literal — preserving
   every other token and
   value. Anchoring matters because mold instantiation re-rolls every
   slot from the recall pools, so the exact original values of a
   multi-slot line are unreachable within the per-mold combination cap;
   a one-edit neighbour is a much stronger prior than a re-rolled mold,
   so anchored candidates rank in a minimal-edit tier. The verifier
   remains the only judge for all of them.
9. **Two anchored edits** (the remaining measured real-history defect:
   ``"snapshot_path": str(root)`` -> ``"snapshot_name": root.name`` needs
   two coordinated edits, so no one-edit neighbour can pass): pairs of
   non-overlapping anchored edits on the same line compete in their own
   tier behind the single edits, ordered by the sum of the two edits'
   ranks in the one-edit list (diagonal order, bounded per line).
   Anchored insertions also accept bare attribute-access donor fragments
   (``.name``, ``.parts`` — no call), extracted from corpus molds like
   attribute-call fragments; without them ``root.name`` is not an
   anchored neighbour at all. Anchored intent words additionally come
   from identifier-shaped oracle assert literals (``snapshot_name``
   names ``name``; free-text expected values name no operation),
   the same specification signal as docstring intent and assert-literal
   recall, disclosed: intent only reorders, the verifier still decides.
10. **In-scope helper-call edits** (held-out round 2: 0/3 -- the fixes
    called a helper already defined in the target, a shape no stream
    produced): anchored candidates wrap a subexpression in a
    one-argument helper defined in the target module (``origin`` ->
    ``safe_origin(origin)``), replace a predicate or whole expression
    with a call to such a helper over a subexpression it contains
    (an incomplete inline predicate -> ``_is_sensitive(Path(...))``),
    or normalise case on both sides of an ``endswith``/``startswith``/
    membership test (``name.lower().endswith(tuple(item.lower() for
    item in extensions))``). The enclosing function itself is never a
    helper for its own line (no self-recursion proposals), imported
    callables are not guessed (unknown arity), and every other token
    stays verbatim. Declared calibration on the round-2 defects; the
    verifier remains the only judge.
11. **None-default toggle** (held-out round 3 diagnosis: the correct
    candidate was absent from the whole generated stream, not merely
    past the budget -- generation, not ranking): ``a or b`` also gets
    the anchored neighbour ``a if a is not None else b``, because a
    falsy-but-valid value (``0``, ``''``) is the classic defect of the
    ``or``-default idiom, and the inverse toggle for an existing
    ``is None`` conditional. Only a call-free left operand (name,
    attribute, subscript) is duplicated, so no call is evaluated
    twice. Declared calibration on one round-3 defect; the other two
    round-3 forms (constant substitution, required-keyword helper)
    were diagnosed but deliberately not fitted.
12. **Condition extension** (held-out round 4 diagnosis, the form
    deletion cannot express: a guard missing a policy check): anchored
    candidates extend an existing predicate with one added disjunct or
    conjunct -- ``P`` -> ``P or helper(x)`` / ``P and x not in CONST``
    -- or a pair of added terms under one connective, where the helper
    is a one-argument function defined in the target, the constant a
    module-level collection, and ``x`` a name in scope at the line
    (most recently bound first) or a predicate subexpression. Finite,
    donor-free, every other token verbatim; singles and pairs compete
    in diagonal order (sum of term ranks), like anchored pairs.
    Declared calibration on the round-4 ``knowledge-sensitive`` defect
    (the pair form); the verifier remains the only judge.
13. **Subexpression deletion** (held-out round 4 diagnosis: the fixes
    removed a conjunct / simplified a prefix test, a shape no stream
    produced): anchored candidates delete exactly one subexpression --
    a ``BoolOp``/``BinOp``/comparison operand, a unary operator, an
    ``IfExp`` branch, a call argument/keyword or single-argument call
    wrapper, a collection element or dict entry, an attribute or a
    subscript (index/slice) -- keeping every other token verbatim.
    Finite and donor-free; larger deletions first. Declared
    calibration on the round-4 defects; the verifier remains the
    only judge (a deletion that merely weakens a guard must still
    pass every oracle test to become a proposal).

14. **Full-signature helper calls** (accumulated held-out diagnosis,
    rounds 1-6: 0/18, and in every round the correct candidate was
    absent from the generated stream, not merely past the budget --
    generation, not ranking; two of the remaining unsolved forms are
    one family: the repairing helper is already defined in the
    target, but it takes two required arguments or a required
    keyword, so the one-argument helper stream (point 10) excludes
    it by construction): anchored candidates wrap a subexpression in
    a call to such a helper, filling its required parameters from
    its own signature -- a parameter whose name is bound in scope
    takes that name, the first otherwise-unfilled positional
    parameter takes the wrapped subexpression, and a required
    keyword with no in-scope name takes the neutral ``''``. One
    deterministic filling per (helper, subexpression), so the stream
    stays finite and small where no such helper exists it is empty
    and costs no budget. Declared as a general form from the
    accumulated diagnosis, not fitted to any one case; the verifier
    remains the only judge.
15. **In-scope ingredient substitution** (next general form declared
    in the README after held-out r7, before measuring it): one anchored
    name/constant subexpression is replaced by an ingredient already
    in scope -- a bound name (recency order), a module collection
    constant, or a type-matched neutral literal (``''``/``0``/``None``)
    -- and, as a pair, two positions take the same neutral literal.
    Assignment targets, call callees and attribute names are never
    substituted; every other token stays verbatim. Finite and bounded
    per line; the dilution cost is measured on the history gate and
    the synthetic corpus before any held-out claim (the real-history
    pool of this repository is exhausted, so no held-out round is
    claimed for this form yet).
This generates single-line repairs only. It does not plan, and composed
structure is limited to one donor fragment spliced into one base mold; a
passing candidate is a proposal for review, not an applied change.
"""

from __future__ import annotations

import ast
import builtins
import functools
import hashlib
import heapq
import itertools
import json
import keyword
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aurix.evaluation.experimental_rerank import score_band_rerank
from aurix.evaluation.ige01 import SkillInstance
from aurix.tools.workspace import list_files, read_text

# Candidate verification runs many times, so it uses a light subprocess
# runner (import the test module, call its plain test_* functions) instead of
# paying pytest startup per candidate. Same isolation boundary as the IGE-01
# oracle — disposable directory, bounded timeout — but pytest fixtures and
# parametrisation are not supported here; instances must use plain asserts.
# Oracle tests may still ``import pytest`` for raises/fail. If pytest is not
# installed in the measuring environment, that import used to kill both the
# oracle and the spectrum runner before any test ran: every candidate failed
# and localization silently vanished, so the search measured the environment,
# not the generator (held-out r12: spectrum 0/0 in a pytest-less env). The
# runners therefore install a minimal raises/fail stub -- only when the real
# pytest cannot be imported -- with Failed deriving from BaseException like
# the real outcome, so semantics match what the spectrum code already handles.
_STUB_BODY = """
_stub = _types.ModuleType("pytest")
class _Failed(BaseException):
    pass
class _Raises:
    def __init__(self, exc, match=None):
        self._exc = exc
        self._match = match
    def __enter__(self):
        return self
    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            raise _Failed("DID NOT RAISE")
        if not issubclass(exc_type, self._exc):
            return False
        if self._match is not None and not _re.search(
                self._match, str(exc)):
            raise _Failed("exception message did not match")
        return True
_stub.Failed = _Failed
_stub.raises = lambda exc, match=None: _Raises(exc, match)
def _fail(msg=""):
    raise _Failed(msg)
_stub.fail = _fail
_sys.modules["pytest"] = _stub
"""
_PYTEST_STUB = (
    "\nimport re as _re, sys as _sys, types as _types\n"
    "try:\n    import pytest as _pytest  # noqa: F401\n"
    "except BaseException:\n"
    + "".join("    " + line + "\n" if line else "\n"
              for line in _STUB_BODY.strip("\n").splitlines()))
# Opt-in (experimental_oracle_pytest_stub): install the same minimal
# stub WITHOUT importing the real pytest (~0.3s CPU per launch, paid
# only for raises/fail). propose_slotfill_repair fail-closed validates
# that source/test_source use no other pytest attribute first.
_PYTEST_STUB_ONLY = (
    "\nimport re as _re, sys as _sys, types as _types\n" + _STUB_BODY)
_RUNNER_BODY = """
import importlib, sys, traceback
module = importlib.import_module(sys.argv[1])
fail_fast = len(sys.argv) > 2 and sys.argv[2] == "fail-fast"
failed = 0
executed = 0
passed_names = []
exceptions = []
for name in sorted(dir(module)):
    if name.startswith("test_"):
        executed += 1
        try:
            getattr(module, name)()
            passed_names.append(name)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:
            traceback.print_exc()
            failed += 1
            exc_name = type(exc).__name__
            exceptions.append(
                "AssertionError" if exc_name == "Failed" else exc_name)
            if fail_fast:
                break
print("AURIX_ORACLE_EXECUTED:%d" % executed)
print("AURIX_ORACLE_PASSED:%d:%s" % (len(passed_names), ",".join(passed_names)))
print("AURIX_ORACLE_EXCEPTIONS:%s" % ",".join(exceptions))
sys.exit(1 if failed else 0)
"""
_RUNNER = _PYTEST_STUB + _RUNNER_BODY
_RUNNER_STUB = _PYTEST_STUB_ONLY + _RUNNER_BODY


def _validate_pytest_stub(instance: SkillInstance) -> None:
    """Fail closed if the stub cannot serve this instance's pytest use."""
    for label, text in (("source", instance.source),
                        ("test_source", instance.test_source)):
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            raise ValueError(
                "experimental_oracle_pytest_stub requires parseable "
                f"{label}: {exc}") from exc
        aliases = {"pytest"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "pytest" and alias.asname:
                        aliases.add(alias.asname)
            elif isinstance(node, ast.ImportFrom) and node.module == "pytest":
                for alias in node.names:
                    if alias.name not in ("raises", "fail"):
                        raise ValueError(
                            "experimental_oracle_pytest_stub supports only "
                            f"pytest.raises/fail, not pytest.{alias.name} "
                            f"in {label}")
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name)
                    and node.value.id in aliases
                    and node.attr not in ("raises", "fail")):
                raise ValueError(
                    "experimental_oracle_pytest_stub supports only "
                    f"pytest.raises/fail, not pytest.{node.attr} in {label}")


def _run_oracle(instance: SkillInstance, source: str, timeout_seconds: int,
                *, pytest_stub: bool = False) -> bool:
    return _run_oracle_detailed(instance, source, timeout_seconds,
                                pytest_stub=pytest_stub)[0]


def _run_oracle_counted(
    instance: SkillInstance, source: str, timeout_seconds: int,
    *, fail_fast: bool = False, pytest_stub: bool = False,
) -> tuple[bool, int]:
    passed, _stderr, executed, _tp, _names = _run_oracle_detailed(
        instance, source, timeout_seconds, fail_fast=fail_fast,
        pytest_stub=pytest_stub)
    return passed, executed


def _test_count(test_source: str) -> int:
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return 0
    return sum(1 for node in tree.body
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
               and node.name.startswith("test_"))


def _run_oracle_detailed(
    instance: SkillInstance, source: str, timeout_seconds: int,
    *, fail_fast: bool = False, with_exceptions: bool = False,
    pytest_stub: bool = False,
) -> tuple:
    """(passed, stderr, tests executed, tests passed, passed names).
    ``fail_fast`` stops candidate
    verification at the first failing test: the verdict is unchanged
    (pass iff every test passes), only executions after a known
    failure are saved. The executed count is the runner's last
    sentinel line; on timeout it is charged as the full test count.
    """
    with tempfile.TemporaryDirectory(prefix="aurix-slotfill-") as tmp:
        root = Path(tmp)
        (root / f"{instance.module_name}.py").write_text(source, encoding="utf-8")
        (root / f"test_{instance.module_name}.py").write_text(
            instance.test_source, encoding="utf-8"
        )
        try:
            argv = [sys.executable, "-c",
                    _RUNNER_STUB if pytest_stub else _RUNNER,
                    f"test_{instance.module_name}"]
            if fail_fast:
                argv.append("fail-fast")
            completed = subprocess.run(
                argv, cwd=root, capture_output=True, text=True,
                timeout=timeout_seconds, check=False,
            )
        except subprocess.TimeoutExpired:
            base = (False, "", _test_count(instance.test_source), 0, ())
            return base + (("TimeoutError",),) if with_exceptions else base
        executed = _test_count(instance.test_source)
        tests_passed, passed_names = 0, ()
        exceptions: tuple[str, ...] = ()
        for line in completed.stdout.splitlines():
            if line.startswith("AURIX_ORACLE_EXECUTED:"):
                try:
                    executed = int(line.rsplit(":", 1)[1])
                except ValueError:
                    pass
            elif line.startswith("AURIX_ORACLE_EXCEPTIONS:"):
                names = tuple(
                    n for n in line.split(":", 1)[1].split(",") if n)
                if all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", n)
                       for n in names):
                    exceptions = names
            elif line.startswith("AURIX_ORACLE_PASSED:"):
                parts = line.split(":", 2)
                try:
                    tests_passed = int(parts[1])
                    passed_names = tuple(
                        n for n in parts[2].split(",") if n)
                except (ValueError, IndexError):
                    tests_passed, passed_names = 0, ()
        if len(passed_names) != tests_passed:
            tests_passed, passed_names = 0, ()
        base = (completed.returncode == 0, completed.stderr, executed,
                tests_passed, passed_names)
        return base + (exceptions,) if with_exceptions else base

# Batch oracle runner (opt-in, experimental_oracle_batch): verify up to
# oracle_batch_size candidates in ONE subprocess, amortising Python
# startup + imports the default runner pays per candidate. Order and
# stop-at-first-pass are identical to sequential verification; each
# candidate gets its own subdirectory (module/test files rewritten),
# and sys.modules/sys.path/cwd/environ are restored between candidates
# so one candidate's pollution cannot decide the next verdict. Results
# stream as JSON lines to a protocol file (candidate prints go to
# DEVNULL and cannot forge them); the parent validates every line and
# falls back to individual _run_oracle_counted runs for any suffix the
# batch did not validly report (hang, crash/os._exit, bad protocol).
# One deliberate divergence: SystemExit/KeyboardInterrupt inside a test
# counts as that candidate failing, where the default runner re-raises
# (sys.exit(0) would read as a pass there).
_BATCH_RUNNER_BODY = """
import importlib.util, json, os, signal, sys
payload = json.load(sys.stdin)
class _BatchTimeout(BaseException):
    pass
def _on_alarm(signum, frame):
    raise _BatchTimeout()
signal.signal(signal.SIGALRM, _on_alarm)
module_name = payload["module_name"]
test_name = "test_" + module_name
protocol = open(payload["protocol_path"], "a", encoding="utf-8")
root = os.getcwd()
for index, source in enumerate(payload["candidates"]):
    saved_modules = dict(sys.modules)
    saved_path = list(sys.path)
    saved_environ = dict(os.environ)
    subdir = os.path.join(root, "cand_%d" % index)
    os.makedirs(subdir, exist_ok=True)
    with open(os.path.join(subdir, module_name + ".py"), "w",
              encoding="utf-8") as fh:
        fh.write(source)
    with open(os.path.join(subdir, test_name + ".py"), "w",
              encoding="utf-8") as fh:
        fh.write(payload["test_source"])
    os.chdir(subdir)
    failed = 0
    executed = 0
    passed_names = []
    exceptions = []
    # Per-candidate deadline inside the batch: a hanging candidate is
    # marked failed (full test count, like a default-runner timeout)
    # and the batch continues. A candidate that swallows the timeout
    # exception or disarms the timer still hits the parent fallback.
    signal.signal(signal.SIGALRM, _on_alarm)
    signal.setitimer(signal.ITIMER_REAL, payload["timeout_seconds"])
    try:
        # Load by file spec, pre-registered in sys.modules: touching
        # sys.path + invalidate_caches() per candidate rescans every
        # path entry and ate the startup saving (measured cycle 2).
        def load(name):
            spec = importlib.util.spec_from_file_location(
                name, os.path.join(subdir, name + ".py"))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            return mod
        candidate_module = load(module_name)
        # Candidate top-level may have replaced its own sys.modules
        # entry; the test must import the real candidate module.
        sys.modules[module_name] = candidate_module
        module = load(test_name)
        for name in sorted(dir(module)):
            if name.startswith("test_"):
                executed += 1
                try:
                    getattr(module, name)()
                    passed_names.append(name)
                except _BatchTimeout:
                    raise
                except BaseException as exc:
                    failed += 1
                    exc_name = type(exc).__name__
                    exceptions.append(
                        "AssertionError" if exc_name == "Failed"
                        else exc_name)
                    if payload["fail_fast"]:
                        break
    except _BatchTimeout:
        failed = max(failed, 1)
        executed = payload["test_count"]
        exceptions.append("TimeoutError")
    except BaseException as exc:
        # Import-time failure: default runner prints no sentinel and the
        # parent charges the full test count; mirror that accounting.
        failed += 1
        exc_name = type(exc).__name__
        exceptions.append(
            "AssertionError" if exc_name == "Failed" else exc_name)
        if executed == 0:
            executed = payload["test_count"]
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        os.chdir(root)
        sys.modules.clear()
        sys.modules.update(saved_modules)
        sys.path[:] = saved_path
        os.environ.clear()
        os.environ.update(saved_environ)
    passed = failed == 0
    protocol.write(json.dumps({"passed": passed,
                               "executed": executed,
                               "tests_passed": len(passed_names),
                               "passed_names": passed_names,
                               "exceptions": exceptions}) + "\\n")
    protocol.flush()
    if passed:
        break
protocol.close()
"""
_BATCH_RUNNER = _PYTEST_STUB + _BATCH_RUNNER_BODY
_BATCH_RUNNER_STUB = _PYTEST_STUB_ONLY + _BATCH_RUNNER_BODY


def _run_oracle_batch(
    instance: SkillInstance, sources: Sequence[str], timeout_seconds: int,
    *, fail_fast: bool = False, detailed: bool = False,
    exceptions: bool = False, pytest_stub: bool = False,
) -> tuple[list[tuple], int]:
    """Verify candidates in one subprocess; (results, launches).

    ``results`` is the prefix up to and including the first passing
    candidate, or every candidate if none passes -- exactly what
    sequential verification would have tried. Any suffix the batch
    subprocess fails to report validly (timeout, crash, malformed
    protocol) is re-verified individually, so verdicts never depend
    on the batch surviving a hostile/broken candidate.
    """
    test_count = _test_count(instance.test_source)
    results: list[tuple] = []
    launches = 0
    if sources:
        launches += 1
        try:
            with tempfile.TemporaryDirectory(prefix="aurix-slotfill-") as tmp:
                protocol_path = Path(tmp) / "protocol.jsonl"
                protocol_path.touch()
                payload = json.dumps({
                    "module_name": instance.module_name,
                    "test_source": instance.test_source,
                    "test_count": test_count,
                    "fail_fast": fail_fast,
                    "timeout_seconds": timeout_seconds,
                    "protocol_path": str(protocol_path),
                    "candidates": list(sources),
                })
                process = subprocess.Popen(
                    [sys.executable, "-c",
                     _BATCH_RUNNER_STUB if pytest_stub
                     else _BATCH_RUNNER], cwd=tmp,
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, text=True,
                    start_new_session=True)
                try:
                    process.communicate(
                        input=payload,
                        timeout=timeout_seconds * len(sources) + 2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        process.kill()
                    process.communicate()
                lines = protocol_path.read_text(
                    encoding="utf-8", errors="replace").splitlines()
            for line in lines[:len(sources)]:
                try:
                    row = json.loads(line)
                except ValueError:
                    break
                passed, executed = row.get("passed"), row.get("executed")
                tests_passed = row.get("tests_passed")
                passed_names = row.get("passed_names")
                exc_names = row.get("exceptions")
                if (not isinstance(passed, bool)
                        or isinstance(executed, bool)
                        or not isinstance(executed, int)
                        or not 0 <= executed <= test_count
                        or (passed and executed != test_count)
                        or (not passed and not fail_fast
                            and executed != test_count)
                        or (detailed and (
                            isinstance(tests_passed, bool)
                            or not isinstance(tests_passed, int)
                            or not 0 <= tests_passed <= executed
                            or not isinstance(passed_names, list)
                            or len(passed_names) != tests_passed
                            or not all(isinstance(n, str)
                                       for n in passed_names)
                            or (passed and tests_passed != test_count)))
                        or (exceptions and (
                            not isinstance(exc_names, list)
                            or len(exc_names) > test_count + 1
                            or not all(
                                isinstance(n, str) and re.fullmatch(
                                    r"[A-Za-z_][A-Za-z0-9_.]*", n)
                                for n in exc_names)
                            or (passed and exc_names)))):
                    break  # invalid protocol: fallback from here
                results.append((passed, executed, tuple(exc_names))
                               if exceptions else
                               (passed, executed, tests_passed,
                                tuple(passed_names)) if detailed
                               else (passed, executed))
                if passed:
                    break
        except OSError:
            results = []
    if results and results[-1][0]:
        return results, launches
    for source in sources[len(results):]:
        launches += 1
        if exceptions:
            passed, _err, executed, _tp, _names, exc_names = (
                _run_oracle_detailed(instance, source, timeout_seconds,
                                     fail_fast=fail_fast, pytest_stub=pytest_stub,
                                     with_exceptions=True))
            results.append((passed, executed, exc_names))
        elif detailed:
            passed, _err, executed, tests_passed, names = (
                _run_oracle_detailed(instance, source, timeout_seconds,
                                     fail_fast=fail_fast,
                                     pytest_stub=pytest_stub))
            results.append((passed, executed, tests_passed, names))
        else:
            passed, executed = _run_oracle_counted(
                instance, source, timeout_seconds, fail_fast=fail_fast,
                pytest_stub=pytest_stub)
            results.append((passed, executed))
        if passed:
            break
    return results, launches


# Spectrum runner: run each test_* once on the baseline, tracing only the
# target module's lines. Modules are re-imported fresh per test so a test
# that monkeypatches the target cannot pollute the next test's coverage.
# Output is one sentinel-prefixed JSON line; test prints cannot forge it
# into a different parse because only the last sentinel line is read and
# every field is re-validated by the parent.
_SPECTRUM_RUNNER_BODY = """
import importlib, json, sys
test_module_name, target_file = sys.argv[1], sys.argv[2]
covered = set()
def tracer(frame, event, arg):
    if frame.f_code.co_filename.rsplit("/", 1)[-1] == target_file:
        if event == "line":
            covered.add(frame.f_lineno)
        return tracer
    return None
probe = importlib.import_module(test_module_name)
names = sorted(n for n in dir(probe) if n.startswith("test_"))[:64]
results = []
for name in names:
    for mod in list(sys.modules):
        if mod == test_module_name or mod + ".py" == target_file:
            del sys.modules[mod]
    module = importlib.import_module(test_module_name)
    covered.clear()
    sys.settrace(tracer)
    try:
        getattr(module, name)()
        passed = True
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException:
        # pytest outcomes (Failed from pytest.raises/fail) derive from
        # BaseException, not Exception; missing them killed the runner
        # and silently dropped localization for the whole search.
        passed = False
    finally:
        sys.settrace(None)
    results.append({"name": name, "passed": passed, "covered": sorted(covered)})
print("AURIX_SPECTRUM:" + json.dumps(results))
"""
_SPECTRUM_RUNNER = _PYTEST_STUB + _SPECTRUM_RUNNER_BODY
_SPECTRUM_RUNNER_STUB = _PYTEST_STUB_ONLY + _SPECTRUM_RUNNER_BODY


def _spectrum_scores(
    instance: SkillInstance, timeout_seconds: int,
    *, pytest_stub: bool = False,
) -> tuple[dict[int, float], int, int, str | None]:
    """Ochiai suspiciousness per 0-based target line, from baseline tests.

    Returns (scores, failing_tests, passing_tests, empty_reason). Any
    failure — timeout, unparseable output, no failing test — yields empty
    scores plus the reason (held-out: spectrum 0/0 in 10/14
    budget_exhausted cases with the cause lost); localization must never
    block or break generation.
    """
    try:
        with tempfile.TemporaryDirectory(prefix="aurix-slotfill-") as tmp:
            root = Path(tmp)
            (root / f"{instance.module_name}.py").write_text(
                instance.source, encoding="utf-8"
            )
            (root / f"test_{instance.module_name}.py").write_text(
                instance.test_source, encoding="utf-8"
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    _SPECTRUM_RUNNER_STUB if pytest_stub
                    else _SPECTRUM_RUNNER,
                    f"test_{instance.module_name}",
                    f"{instance.module_name}.py",
                ],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
        payload = None
        for line in completed.stdout.splitlines():
            if line.startswith("AURIX_SPECTRUM:"):
                payload = line[len("AURIX_SPECTRUM:"):]
        if payload is None:
            tail = completed.stderr.strip().splitlines()
            detail = f": {tail[-1][:200]}" if tail else ""
            return {}, 0, 0, f"runner_no_output{detail}"
        results = json.loads(payload)
        if not isinstance(results, list):
            return {}, 0, 0, "bad_payload"
        failing = [r for r in results if isinstance(r, dict) and r.get("passed") is False]
        passing = [r for r in results if isinstance(r, dict) and r.get("passed") is True]
        if not failing:
            reason = "no_failing_tests" if passing else "no_tests"
            return {}, 0, len(passing), reason

        def covered_lines(rows: list[dict[str, Any]]) -> Counter[int]:
            counts: Counter[int] = Counter()
            for row in rows:
                covered = row.get("covered")
                if isinstance(covered, list):
                    counts.update(
                        {ln - 1 for ln in covered if isinstance(ln, int) and ln >= 1}
                    )
            return counts

        failed_cover = covered_lines(failing)
        passed_cover = covered_lines(passing)
        total_failing = len(failing)
        scores = {
            line_index: count
            / math.sqrt((count + passed_cover[line_index]) * total_failing)
            for line_index, count in failed_cover.items()
        }
        return scores, total_failing, len(passing), None if scores else "no_covered_lines"
    except subprocess.TimeoutExpired:
        return {}, 0, 0, "timeout"
    except (OSError, ValueError) as exc:
        return {}, 0, 0, f"error: {type(exc).__name__}: {exc}"[:200]


_TOKEN = re.compile(
    r"""(?P<string>'[^'\n]*'|"[^"\n]*")|(?P<number>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_]\w*)"""
)
def _traceback_scores(stderr: str, instance: SkillInstance) -> dict[int, float]:
    """Fallback localization from the baseline oracle traceback.

    Only used when the spectrum is empty; budget and spectrum ordering are
    unchanged. Target-module frames score 1.0. A wrong-value assert has no
    target frame, so also score the body lines of target functions called
    by the failing tests named in the traceback.
    """
    frames = re.findall(
        rf'File "[^"]*/{re.escape(instance.module_name)}\.py", line (\d+)', stderr
    )
    scores = {int(line) - 1: 1.0 for line in frames}
    failing_tests = set(
        re.findall(
            rf'File "[^"]*/test_{re.escape(instance.module_name)}\.py", '
            r"line \d+, in (test_\w+)",
            stderr,
        )
    )
    if not failing_tests:
        return scores
    try:
        test_tree = ast.parse(instance.test_source)
        source_tree = ast.parse(instance.source)
    except SyntaxError:
        return scores
    called = {
        node.func.id
        for fn in test_tree.body
        if isinstance(fn, ast.FunctionDef) and fn.name in failing_tests
        for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    for fn in source_tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in called:
            for node in fn.body:
                scores[node.lineno - 1] = 1.0
    return scores


_MAX_CANDIDATES = 300
_MAX_COMBOS_PER_MOLD = 64
_MAX_VALUES_PER_TYPE = 12
_MAX_MOLDS_PER_LINE = 256  # bounds stream memory; rank beyond this is unreachable
# within the candidate budget unless nearly every earlier candidate is invalid
_MAX_BASE_MOLDS_FOR_COMPOSITION = 16
_MAX_ATTRIBUTE_FRAGMENTS = 64
_MAX_COMPOSED_PER_LINE = 128
_COMPOSITION_PENALTY = 1  # a composed mold must be structurally closer to win
_INTENT_BONUS = 2  # docstring naming the donor operation outranks junk fragments
# Rank penalty for a line no failing test covers (score 0); a line every
# failing test covers and no passing test does (score 1) pays nothing.
# Bounded so uncovered lines stay reachable inside the candidate budget.
_LOCALIZATION_PENALTY = 32
_MAX_TEST_LITERALS = 4  # assert literals reserved per type in the recall pool
_MAX_ANCHORED_PER_LINE = 32  # one-edit neighbours rendered per eligible line
_ANCHORED_RANK = 6  # minimal-edit tier: behind the best molds, ahead of re-rolls
# Swap neighbours (boolean/comparison flip) are finite and donor-free,
# the strongest one-edit prior; at the anchored rank the measured
# check=False->True swap was never reached within 300 candidates
# among 13 localized lines, so swaps rank in their own earlier tier.
_SWAP_RANK = 2
_MAX_ATTRIBUTE_ACCESS_FRAGMENTS = 32  # bare ``.name`` donors for anchored edits
_MAX_ANCHORED_PAIRS_PER_LINE = 64  # two-edit neighbours rendered per line
# Pairs share the single anchored tier (stream order puts singles first
# on ties, so a sufficient one-edit neighbour is not preempted); at rank
# 10 the measured snapshot_name pair was never reached within 300 among
# 11 localized lines, at rank 6 it is reached at 267. Calibrated on the
# measured real-history targets, like _SWAP_RANK, and disclosed as such.
_ANCHORED_PAIR_RANK = 6
# Cross-stream pairs (conjunct deletion + helper substitution) are two
# finite anchored edits like the deletion/helper singles they combine, so
# they rank at the deletion tier, behind those singles by stream order.
# Declared calibration on the held-out r12 diagnosis: at the anchored-pair
# tier only 8 of 22 cross pairs were reached inside the 300 budget.
_CROSS_PAIR_RANK = 4
# Literal edits (escape variant, assert-number substitution, assert-literal
# element insertion into a list/tuple/set) are finite and specification-led
# like swaps, so they rank just behind swaps in their own stream instead of
# flooding the fragment-insertion list. Calibrated on the three held-out
# history defects that motivated them (declared calibration, research/
# slotfill README); the assert-literal bound is wider than the recall-pool
# reserve because an expected element can sit past the first four asserts.
_LITERAL_RANK = 3
# Operator-negation neighbours (opt-in only, experimental_operator_negation):
# membership/identity/boolean one-token flips no existing family generates.
# Finite and donor-free like swaps; rank fixed a priori at the literal tier
# (behind swaps), not fitted on the history pool. Gate pre-registered in
# research/slotfill/operator_negation_e2e.py before any run.
_OPERATOR_NEGATION_RANK = 3
_MAX_OPERATOR_NEGATION_PER_LINE = 16
# Arithmetic neighbours (opt-in only, experimental_arithmetic): BinOp/
# AugAssign one-token flips no existing family generates. Finite and
# donor-free like swaps; rank fixed a priori at the literal tier.
# Gate pre-registered in research/slotfill/arithmetic_e2e.py.
_ARITHMETIC_RANK = 3
_MAX_ARITHMETIC_PER_LINE = 16
# Transposition neighbours (opt-in only, experimental_transposition):
# adjacent call arguments / non-commutative BinOp operands swapped.
# Finite and donor-free; rank fixed a priori at the literal tier.
# Gate pre-registered in research/slotfill/transposition_e2e.py.
_TRANSPOSITION_RANK = 3
_MAX_TRANSPOSITION_PER_LINE = 16
# Off-by-one neighbours (opt-in only, experimental_off_by_one): int
# literal +/-1, a family no stream generates (literal edits substitute
# oracle-assert numbers only). Rank 8 measured unreachable (0 tried,
# n=24); rank-3 opt-in families failed by dilution. Rank 5 cap 8 also
# failed by dilution (@50 6<7, candidate-cap 49->>50, 2 tried). Cap
# 1/line (first neighbour only) at rank 5 still never reached top-50
# held-out (0 tried, @50 4=4, no dilution). Late-slot opt-in
# (experimental_off_by_one_late_slot) instead reserves positions
# 41,43,45,47,49 for this family: first 40 identical to default, tail
# displacement only. Gate: research/slotfill/off_by_one_late_slot_e2e.py.
_OFF_BY_ONE_RANK = 5
_MAX_OFF_BY_ONE_PER_LINE = 1
# Not-toggle neighbours (opt-in only, experimental_not_toggle_late_slot):
# remove unary ``not`` / insert ``not (expr)`` on if/while/ifexp test,
# return and assign value -- no stream generates the insertion (swap is
# True/False/comparison, operator-negation is in/is/and/or). Scheduled
# directly into late slots 41/43/45/47/49, the only scheduling that
# reached the budget without dilution in the off-by-one cycles.
# Gate: research/slotfill/not_toggle_late_slot_e2e.py.
_NOT_TOGGLE_RANK = 5
_MAX_NOT_TOGGLE_PER_LINE = 1
# Antonym-call neighbours (opt-in only, experimental_antonym_late_slot):
# min<->max, any<->all, upper<->lower, startswith<->endswith,
# lstrip<->rstrip, keys<->values as Call func -- no stream swaps
# callable identity (helper wraps, swap is True/False/comparison).
# Late slots 41/43/45/47/49 like not-toggle. Gate:
# research/slotfill/antonym_late_slot_e2e.py.
_ANTONYM_RANK = 5
_MAX_ANTONYM_PER_LINE = 1
_ANTONYM_CALLS = {"min": "max", "max": "min", "any": "all", "all": "any",
                  "upper": "lower", "lower": "upper",
                  "startswith": "endswith", "endswith": "startswith",
                  "lstrip": "rstrip", "rstrip": "lstrip",
                  "keys": "values", "values": "keys"}
# Sign-toggle neighbours (opt-in only, experimental_sign_toggle_late_slot):
# remove unary ``-`` / insert ``-(expr)`` on return/assign numeric-looking
# value -- sign error; no stream generates the insertion (arithmetic is
# binary). Late slots 41/43/45/47/49 like antonym. Gate:
# research/slotfill/sign_toggle_late_slot_e2e.py.
_SIGN_TOGGLE_RANK = 5
_MAX_SIGN_TOGGLE_PER_LINE = 1
# Index-toggle neighbours (opt-in only, experimental_index_toggle_late_slot):
# index 0<->-1, remove existing ``[::-1]`` or append ``[::-1]`` to a
# return/assign value -- endpoint/order error; no stream generates the
# reversal insertion or -1->0 as endpoint. Late slots like sign-toggle.
# Gate: research/slotfill/index_toggle_late_slot_e2e.py.
_INDEX_TOGGLE_RANK = 5
_MAX_INDEX_TOGGLE_PER_LINE = 1
# Sorted-toggle neighbours (opt-in only, experimental_sorted_toggle_late_slot):
# remove existing ``sorted(expr)`` or wrap return/assign value in
# ``sorted(...)`` -- canonical-order error; no stream generates it
# (index-toggle is reversal/endpoint, antonym has no sorted).
# Late slots 41/43/45/47/49 like index-toggle.
# Gate: research/slotfill/sorted_toggle_late_slot_e2e.py.
_SORTED_TOGGLE_RANK = 5
_MAX_SORTED_TOGGLE_PER_LINE = 1
# Ternary-swap neighbours (opt-in only,
# experimental_ternary_swap_late_slot): swap the branches of the
# outermost conditional expression ``a if c else b`` -> ``b if c
# else a`` -- inverted-branch error; no stream generates it (swap is
# True/False/comparison, transposition is call args/BinOp operands,
# not-toggle inserts ``not``). Late slots 41/43/45/47/49 like
# sorted-toggle. Gate: research/slotfill/ternary_swap_late_slot_e2e.py.
_TERNARY_SWAP_RANK = 5
_MAX_TERNARY_SWAP_PER_LINE = 1
# Len-toggle neighbours (opt-in only, experimental_len_toggle_late_slot):
# remove existing ``len(expr)`` or wrap return/assign value in
# ``len(...)`` -- cardinality error; no stream generates it
# (sorted-toggle is order, antonym has no len). Late slots
# 41/43/45/47/49 like ternary-swap (which measured tried=0 held-out).
# Gate: research/slotfill/len_toggle_late_slot_e2e.py.
_LEN_TOGGLE_RANK = 5
_MAX_LEN_TOGGLE_PER_LINE = 1
# Abs-toggle neighbours (opt-in only, experimental_abs_toggle_late_slot):
# remove existing ``abs(expr)`` or wrap a numeric-looking return/assign
# value in ``abs(...)`` -- magnitude error; no stream generates it
# (sign-toggle inverts with ``-(expr)``, arithmetic is binary, antonym
# has no abs). Late slots 41/43/45/47/49 like len-toggle.
# Gate: research/slotfill/abs_toggle_late_slot_e2e.py.
_ABS_TOGGLE_RANK = 5
_MAX_ABS_TOGGLE_PER_LINE = 1
# Round-toggle neighbours (opt-in only, experimental_round_toggle_late_slot):
# remove existing round(expr[, n]) or wrap a numeric-looking
# return/assign value in round(...) -- rounding error; no stream
# generates it (abs/sign/len/sorted are magnitude/sign/cardinality/
# order, arithmetic is binary, literal edits substitute assert
# numbers only). Late slots 41/43/45/47/49 like abs-toggle.
# Gate: research/slotfill/round_toggle_late_slot_e2e.py.
_ROUND_TOGGLE_RANK = 5
_MAX_ROUND_TOGGLE_PER_LINE = 1
# Strip-toggle neighbours (opt-in only, experimental_strip_toggle_late_slot):
# remove an existing no-arg .strip() call (chains included) or
# append .strip() to a text-like return/assign value --
# whitespace-normalisation error; no stream generates it (antonym
# swaps upper/lower/lstrip/rstrip but never inserts/removes strip,
# helper edits wrap only target-defined helpers). Late slots
# 41/43/45/47/49 like round-toggle.
# Gate: research/slotfill/strip_toggle_late_slot_e2e.py.
_STRIP_TOGGLE_RANK = 5
_MAX_STRIP_TOGGLE_PER_LINE = 1
_MAX_LITERAL_ASSERT_VALUES = 8
_MAX_LITERAL_EDITS_PER_LINE = 32
# In-scope helper-call edits (wrap a subexpression in a one-argument
# helper already defined in the target, replace a predicate/whole
# expression with a call to it, or normalise case on both sides of an
# endswith/startswith/membership test) are finite and anchored like
# literal edits, so they rank just behind them. Calibrated on the three
# held-out round-2 history defects that motivated them (declared
# calibration, research/slotfill README); helpers are target-defined
# only -- imported callables have unknown arity and are not guessed.
_HELPER_RANK = 4
_MAX_HELPERS = 8
_MAX_HELPER_EDITS_PER_LINE = 48
# None-default toggle (``a or b`` <-> ``a if a is not None else b``) is
# finite and donor-free like swaps, but a larger rewrite, so it ranks
# behind the helper stream. Declared calibration on one held-out
# round-3 defect (research/slotfill README diagnosis).
_NONE_DEFAULT_RANK = 5
_MAX_NONE_DEFAULT_PER_LINE = 8
# Subexpression deletion (point 12) is finite and donor-free like the
# none-default toggle, so it shares that tier, ahead of fragment
# insertion. Declared calibration on the held-out round-4 defects
# (research/slotfill README diagnosis).
_DELETION_RANK = 5
_MAX_DELETION_EDITS_PER_LINE = 32
# Condition extension (point 12) is finite and anchored like the helper
# stream but adds a whole term, so it shares the deletion tier.
# Declared calibration on the round-4 knowledge-sensitive defect
# (research/slotfill README diagnosis); terms are in-scope only.
_CONDITION_EXTENSION_RANK = 5
_MAX_CONDITION_EXTENSION_PER_LINE = 32
_MAX_EXTENSION_TERMS = 24
_MAX_EXTENSION_ARGS = 6
_MAX_EXTENSION_CONSTANTS = 8
# Ingredient substitution (point 15) is finite and anchored, but its
# pool is wider than a toggle: at the deletion tier it cost the slug
# synthetic +3 candidates (45->48, measured), so it ranks behind the
# anchored tier instead; the per-line cap bounds the rest.
_INGREDIENT_RANK = 7
_MAX_INGREDIENT_EDITS_PER_LINE = 32
_MAX_INGREDIENT_NAMES = 6
# Guard-statement generation (point 16): a ``pass`` placeholder where a
# statement is missing gains finite in-scope guards -- membership /
# None / falsy checks raising ValueError, or a bare helper call. Pass
# lines are rare, so dilution elsewhere is near zero; shares the
# deletion tier. Declared calibration on the held-out round-7/8
# missing-statement diagnosis (research/slotfill README).
_GUARD_RANK = 5
_MAX_GUARD_EDITS_PER_LINE = 32
_MAX_GUARD_NAMES = 6
# Except-tuple insertion (point 17): an ``except`` clause gains one
# exception name from the oracle test / builtin pool. Finite and
# anchored like literal edits, shares their tier; only except lines
# qualify. Declared calibration on the r9 diagnosis (the precise
# +RecursionError repair was never generated).
_EXCEPT_RANK = 3
_MAX_EXCEPT_EDITS_PER_LINE = 16
_BUILTIN_EXCEPTIONS = (
    "RecursionError", "ValueError", "TypeError", "KeyError", "IndexError",
    "AttributeError", "RuntimeError", "OSError", "UnicodeError",
    "OverflowError", "ZeroDivisionError", "StopIteration",
)
# Comparison operators eligible for anchored swap neighbours; the
# lookarounds keep shifts (<<, >>), arrows (->) and augmented assignment
# out. Complement first, then the boundary (off-by-one) neighbour.
_COMPARISON = re.compile(r"(?<![<>=!+\-*/%&|^~])(==|!=|<=|>=|<|>)(?![<>=])")
_COMPARISON_SWAPS = {
    "==": ("!=",),
    "!=": ("==",),
    "<": (">=", "<="),
    ">": ("<=", ">="),
    "<=": (">", "<"),
    ">=": ("<", ">"),
}


_SLOT_PARTS = frozenset({"{name}", "{number}", "{string}"})
# Precompiled: prepare/generation run these over every corpus mold;
# string patterns paid re._compile cache lookup per call.
_LITERAL_TOKEN_RE = re.compile(r"[A-Za-z_]\w*|[^\w\s]")
_FRAGMENT_CALL_RE = re.compile(r"\.([A-Za-z_]\w*)\(")
_FRAGMENT_BINOP_RE = re.compile(
    r"\s(//|\*\*|[+\-*/%])\s(\{(?:name|number|string)\})")
_FRAGMENT_ATTR_RE = re.compile(r"\.([A-Za-z]\w*)\b(?!\s*\()")
_CALL_ATTRIBUTE_RE = re.compile(r"\.([A-Za-z_]\w*)\s*\(")


@functools.lru_cache(maxsize=16384)
def _typed_tokens_tuple(text: str) -> tuple[tuple[str, str], ...]:
    """Tokenise keeping each token's slot-type classification.

    Cached: mold literal parts repeat across molds (88% in
    corpus50) and every composed mold retokenised them to build
    its distance masks (part_token_cache_e2e). The tuple is
    immutable, so sharing it cannot leak mutation.
    """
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
    return tuple(tokens)


def _typed_tokens(text: str) -> list[tuple[str, str]]:
    """Tokenise a line keeping the slot-type classification of each token."""
    return list(_typed_tokens_tuple(text))


@functools.lru_cache(maxsize=16384)
def _typed_tokens_for_parts(
    parts: tuple[str, ...],
) -> tuple[tuple[str, str], ...]:
    # Derived data keyed by parts, not by Mold object: the plain
    # path rebuilds corpus molds per propose (new objects, same
    # parts), so per-object cached_property recomputed typed/
    # literal/masks per instance (parts_derived_cache_e2e).
    tokens: list[tuple[str, str]] = []
    for part in parts:
        if part in _SLOT_PARTS:
            tokens.append(("slot", part[1:-1]))
        else:
            tokens.extend(_typed_tokens_tuple(part))
    return tuple(tokens)


@functools.lru_cache(maxsize=16384)
def _literal_tokens_for_parts(parts: tuple[str, ...]) -> frozenset[str]:
    return frozenset(
        token
        for part in parts
        if part not in _SLOT_PARTS
        for token in _LITERAL_TOKEN_RE.findall(part)
    )


@functools.lru_cache(maxsize=16384)
def _call_attributes_for_parts(
    parts: tuple[str, ...],
) -> frozenset[str]:
    # Derived by parts like typed/literal tokens: the additive
    # composition filter re-ran join+regex+set per (base,
    # fragment) pair although interned composed molds repeat
    # across lines/instances (call_attributes_cache_e2e).
    return frozenset(_CALL_ATTRIBUTE_RE.findall("".join(parts)))


@functools.lru_cache(maxsize=16384)
def _distance_masks_for_parts(
    parts: tuple[str, ...],
) -> tuple[tuple[tuple[str, int], ...], tuple[tuple[str, int], ...],
           int, int, int]:
    # Stored as immutable items; each Mold rebuilds its own
    # dicts so no mutable state is shared between molds.
    literal: dict[str, int] = {}
    slot: dict[str, int] = {}
    index = 0
    for part in parts:
        if part in _SLOT_PARTS:
            text = part[1:-1]
            slot[text] = slot.get(text, 0) | (1 << index)
            index += 1
        else:
            for _kind, text in _typed_tokens_tuple(part):
                literal[text] = literal.get(text, 0) | (1 << index)
                index += 1
    return (tuple(literal.items()), tuple(slot.items()),
            (1 << index) - 1, 1 << (index - 1) if index else 0, index)


@dataclass(frozen=True)
class Mold:
    """A line shape with typed slots: parts alternate literal/slot-type."""

    parts: tuple[str, ...]  # literal text or "{name}"/"{number}"/"{string}"
    slot_types: tuple[str, ...]

    @functools.cached_property
    def literal_tokens(self) -> frozenset[str]:
        # Cached by parts (parts_derived_cache_e2e): generation
        # loops access this per mold per instance and the plain
        # path rebuilds mold objects with the same parts.
        return _literal_tokens_for_parts(self.parts)

    @functools.cached_property
    def call_attributes(self) -> frozenset[str]:
        # Attribute names called in the shape; cached by parts
        # (call_attributes_cache_e2e), frozenset immutable.
        return _call_attributes_for_parts(self.parts)

    @functools.cached_property
    def typed_tokens(self) -> tuple[tuple[str, str], ...]:
        # Cached by parts (parts_derived_cache_e2e), like
        # literal_tokens; the tuple is immutable and shared.
        return _typed_tokens_for_parts(self.parts)

    @functools.cached_property
    def _distance_masks(
        self,
    ) -> tuple[dict[str, int], dict[str, int], int, int, int]:
        # Bit-parallel Levenshtein masks (Myers/Hyyro): literal
        # tokens match by text, slots match by target token type --
        # exactly the old DP's substitution rule. Carries all_bits/
        # top_bit/length so _structural_distance does not recompute
        # them per pair (rank_consolidation_e2e). Cached by parts
        # as immutable items; dicts are rebuilt per mold so no
        # mutable state is shared (parts_derived_cache_e2e).
        literal_items, slot_items, all_bits, top_bit, length = \
            _distance_masks_for_parts(self.parts)
        return (dict(literal_items), dict(slot_items),
                all_bits, top_bit, length)

    @functools.cached_property
    def statement_kind(self) -> str:
        # A mold starting with a slot is an assignment/expression
        # shape; it must not replace a keyword-headed line (and
        # vice versa). Cached: the rank filter asked per mold per
        # line (rank_consolidation_e2e).
        first = self.parts[0].strip() if self.parts else ""
        if not first:
            return "expr"
        head = first.split(" ")[0].rstrip(":")
        return head if keyword.iskeyword(head) else "expr"


@functools.lru_cache(maxsize=16384)
def extract_mold(line: str) -> Mold | None:
    """Turn one source line into a mold, or None if it has no reusable shape.

    Interned by line (extract_mold_interning_e2e): the plain path
    re-extracts every corpus line per propose, rebuilding fresh
    Molds that lose their cached_property derived data. Pure
    function of the line; Mold is frozen and its mask dicts are
    read-only internally, as with interned composed molds.
    """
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
    return _molds_and_frequencies(sources)[0]


@functools.lru_cache(maxsize=1024)
def _source_molds_cached(
    source: str,
) -> tuple[tuple[Mold, int], ...]:
    # Cached by source: the plain path re-scanned every corpus
    # line per propose (profile: 0.80s of a 10.6s warm r14 n=3
    # run). (mold, count) pairs in the source's first-seen order;
    # merging them in source order preserves the global
    # first-seen order and counts exactly. Tuples are immutable
    # and the wrapper returns a fresh list/Counter, so mutation
    # isolation and semantics/order are identical (gate:
    # research/slotfill/source_molds_cache_e2e.py).
    counts: Counter[Mold] = Counter()
    for line in source.splitlines():
        mold = extract_mold(line)
        if mold is not None:
            counts[mold] += 1
    return tuple(counts.items())


def _molds_and_frequencies(
    sources: Sequence[str],
) -> tuple[list[Mold], Counter[Mold]]:
    """Unique molds (first-seen order) + frequencies in ONE pass.

    prepare_slotfill_corpus and the plain propose path used to
    extract every corpus line's mold twice (extract_molds, then a
    separate frequency loop); this is the single shared pass, with
    identical order/counts (gate research/slotfill/
    prepare_cache_e2e.py).
    """
    molds, frequencies = _corpus_molds_cached(tuple(sources))
    # Fresh list + Counter copy (order preserved): the cached
    # tuple/Counter are never exposed, so mutation isolation and
    # semantics/order are identical (gate: research/slotfill/
    # corpus_molds_cache_e2e.py).
    return list(molds), frequencies.copy()


@functools.lru_cache(maxsize=16)
def _corpus_molds_cached(
    sources: tuple[str, ...],
) -> tuple[tuple[Mold, ...], Counter[Mold]]:
    # Cached by corpus: merging the per-source (mold, count)
    # pairs still cost ~5ms per plain propose (4654 entries for
    # corpus50; per-source cache alone failed its wall gate at
    # ratio 0.225). One dict does both jobs on a miss: its keys
    # are the molds in global first-seen order and its values
    # the summed counts.
    frequencies: dict[Mold, int] = {}
    get = frequencies.get
    for source in sources:
        for mold, count in _source_molds_cached(source):
            frequencies[mold] = get(mold, 0) + count
    return tuple(frequencies), Counter(frequencies)


@dataclass(frozen=True)
class Fragment:
    """A donor segment extracted from a corpus mold for composition."""

    shape: str  # e.g. ".lower()", ".replace({string}, {string})", " + {name}"
    kind: str  # "attribute_call" or "binary_operator"
    attribute: str | None = None
    frequency: int = 1


def extract_fragments(
    molds: Sequence[Mold], frequencies: Counter[Mold] | None = None
) -> list[Fragment]:
    """Donor fragments from corpus molds, most frequent first.

    Attribute-call segments keep their argument slots; binary-operator
    tails keep the following slot; bare public attribute accesses
    (``.name``, not a call) are donor fragments for anchored insertion
    only. Fragments are bounded (length and slot count) so composition
    cannot splice an unbounded expression.
    """
    # Cached by (molds, per-mold weights): the plain path re-scanned
    # every corpus mold per propose (profile: 0.75s cumulative over
    # 3 warm r14 proposes). Pure function of the key; the cached
    # tuple of frozen Fragments is never exposed and the wrapper
    # returns a fresh list, so mutation isolation and
    # semantics/order are identical (gate:
    # research/slotfill/fragments_cache_e2e.py).
    molds_tuple = tuple(molds)
    # Weights aligned with molds (extra frequency entries never
    # read, missing counts are 0): hashing the mold tuple once
    # instead of again inside frequency items.
    weights = (tuple(map(frequencies.__getitem__, molds_tuple))
               if frequencies is not None else None)
    return list(_extract_fragments_cached(molds_tuple, weights))


@functools.lru_cache(maxsize=16)
def _extract_fragments_cached(
    molds: tuple[Mold, ...],
    weights: tuple[int, ...] | None,
) -> tuple[Fragment, ...]:
    counts: Counter[tuple[str, str, str | None]] = Counter()
    for index, mold in enumerate(molds):
        shape = "".join(mold.parts)
        weight = weights[index] if weights is not None else 1
        for match in _FRAGMENT_CALL_RE.finditer(shape):
            depth = 0
            end = None
            for index in range(match.end() - 1, len(shape)):
                if shape[index] == "(":
                    depth += 1
                elif shape[index] == ")":
                    depth -= 1
                    if depth == 0:
                        end = index + 1
                        break
            if end is None:
                continue
            fragment = shape[match.start() : end]
            if len(fragment) <= 48 and fragment.count("{") <= 2:
                counts[(fragment, "attribute_call", match.group(1))] += weight
        for match in _FRAGMENT_BINOP_RE.finditer(shape):
            fragment = f" {match.group(1)} {match.group(2)}"
            counts[(fragment, "binary_operator", None)] += weight
        for match in _FRAGMENT_ATTR_RE.finditer(shape):
            counts[(f".{match.group(1)}", "attribute_access", match.group(1))] += weight
    return tuple(
        Fragment(shape=shape, kind=kind, attribute=attribute, frequency=count)
        for (shape, kind, attribute), count in sorted(
            counts.items(), key=lambda item: (-item[1], item[0][0])
        )
    )


@functools.lru_cache(maxsize=1024)
def _source_literals_cached(
    source: str,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    # Cached by source: the plain path re-parsed every corpus
    # source per propose for recall counters (profile: ~10s of a
    # 24s warm r14 n=3 run). Tuples are immutable; the wrapper
    # below returns fresh lists, so mutation isolation and
    # semantics/order are identical (gate:
    # research/slotfill/source_literals_cache_e2e.py).
    strings: list[str] = []
    numbers: list[str] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return (), ()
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
    return tuple(strings), tuple(numbers)


def _source_literals(source: str) -> tuple[list[str], list[str]]:
    """String/number literal reprs in source order, docstrings excluded."""
    strings, numbers = _source_literals_cached(source)
    return list(strings), list(numbers)


def _corpus_literal_counters(
    corpus: Sequence[str],
) -> tuple[Counter[str], Counter[str]]:
    """Corpus string/number literal frequencies for recall pools."""
    strings: Counter[str] = Counter()
    numbers: Counter[str] = Counter()
    for source in corpus:
        source_strings, source_numbers = _source_literals(source)
        strings.update(source_strings)
        numbers.update(source_numbers)
    return strings, numbers


@dataclass(frozen=True)
class PreparedSlotfillCorpus:
    """Immutable corpus preparation, reusable across instances.

    ``prepare_slotfill_corpus`` freezes exactly what
    ``propose_slotfill_repair`` otherwise recomputes per instance
    (molds, mold frequencies, IDF document frequencies, donor
    fragments, single-mold shapes); passing this object as ``corpus``
    skips that recomputation with identical generation. Counters are
    stored as sorted tuples so reuse cannot mutate the preparation.
    """

    corpus: tuple[str, ...]
    molds: tuple[Mold, ...]
    frequencies: tuple[tuple[Mold, int], ...]
    document_frequency: tuple[tuple[str, int], ...]
    fragments: tuple[Fragment, ...]
    single_mold_shapes: frozenset[str]
    fingerprint: str
    # Recall-pool corpus literal frequencies, frozen so propose does
    # not re-parse every corpus source per instance (profile: recall
    # re-parse was 5.4s of a 14.4s budget10 propose). Empty on a
    # hand-built object: propose then recomputes (plain path).
    corpus_string_literals: tuple[tuple[str, int], ...] = ()
    corpus_number_literals: tuple[tuple[str, int], ...] = ()


def prepare_slotfill_corpus(
    corpus: Sequence[str],
) -> PreparedSlotfillCorpus:
    """Prepare ``corpus`` once for reuse; see PreparedSlotfillCorpus."""
    if isinstance(corpus, PreparedSlotfillCorpus):
        return corpus
    sources = tuple(corpus)
    if not sources or not all(isinstance(src, str) for src in sources):
        raise ValueError(
            "prepare_slotfill_corpus requires a non-empty corpus of strings")
    molds, frequencies = _molds_and_frequencies(sources)
    document_frequency: Counter[str] = Counter()
    for mold in molds:
        document_frequency.update(mold.literal_tokens)
    string_literals, number_literals = _corpus_literal_counters(sources)
    digest = hashlib.sha256()
    for source in sources:
        encoded = source.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return PreparedSlotfillCorpus(
        corpus=sources,
        molds=tuple(molds),
        frequencies=tuple(sorted(
            frequencies.items(), key=lambda item: "".join(item[0].parts))),
        document_frequency=tuple(sorted(document_frequency.items())),
        fragments=tuple(extract_fragments(molds, frequencies)),
        single_mold_shapes=frozenset("".join(mold.parts) for mold in molds),
        fingerprint=digest.hexdigest(),
        corpus_string_literals=tuple(sorted(string_literals.items())),
        corpus_number_literals=tuple(sorted(number_literals.items())),
    )


@functools.lru_cache(maxsize=16384)
def _mold_from_shape(shape: str) -> Mold:
    # Interned: composed molds are rebuilt per line/instance, so the
    # same shape kept losing its cached_property derived data
    # (typed_tokens/literal_tokens/distance masks). Mold is frozen
    # and equal by value; reusing the instance only preserves those
    # caches (gate: research/slotfill/mold_interning_e2e.py).
    parts = tuple(re.split(r"(\{(?:name|number|string)\})", shape))
    slot_types = tuple(
        part[1:-1] for part in parts if part in _SLOT_PARTS
    )
    return Mold(parts=parts, slot_types=slot_types)


def _compose_molds(
    base: Mold, fragments: Sequence[Fragment], *, internal: bool = False
) -> list[tuple[Mold, Fragment]]:
    # Cached by (base, donor tuple, internal): the same bases
    # recur across lines/instances (259 calls, 185 unique in the
    # r14 profile) and composition is a pure function of frozen
    # inputs returning interned molds. A fresh list is handed
    # out so callers cannot mutate the cached tuple's contents
    # (compose_cache_e2e).
    key = fragments if isinstance(fragments, tuple) else tuple(fragments)
    return list(_compose_molds_cached(base, key, internal))


@functools.lru_cache(maxsize=4096)
def _compose_molds_cached(
    base: Mold, fragments: tuple[Fragment, ...], internal: bool
) -> tuple[tuple[Mold, Fragment], ...]:
    """Splice each donor fragment into a base mold at eligible points.

    Attribute calls are inserted before an existing chain call, appended
    to a chain/expression ending in ``)`` or a name slot, or spliced
    after a ``{name}`` slot inside an expression — a comprehension
    element (``{name} in {name} for ...``), call argument or operand —
    where the following text shows the name is a complete operand (an
    operator/keyword, comma or closing bracket follows, not ``.`` or
    ``(``). Binary-operator tails are appended to an expression ending
    in a slot or ``)``. A fragment whose attribute already occurs in
    the base is skipped, so composition never proposes
    ``.strip().strip()``.
    """
    shape = "".join(base.parts)
    chain_positions = [
        match.start() for match in re.finditer(r"\.[A-Za-z_]\w*\(", shape)
    ]
    # Internal splices are opt-in per base: enabling them on every
    # top-ranked corpus mold flooded the slug real-corpus budget
    # (63 -> budget_exhausted, composed 254/300), because each base
    # gained a fragment variant per internal name slot. The caller
    # enables them only for the target line's own mold, where the
    # anchored candidates also operate.
    internal_positions = [
        match.end()
        for match in re.finditer(r"\{name\}", shape)
        if match.end() < len(shape)
        and re.match(
            r"\s+(?:in|is|and|or|if|else|for)\b|\s*[,)\]}:]"
            r"|\s*(?:==|!=|<=|>=|<|>|\+|-|\*|/|%|//|\*\*)",
            shape[match.end() :],
        )
    ]
    composed: dict[str, tuple[Mold, Fragment]] = {}
    for fragment in fragments:
        if fragment.kind == "attribute_call":
            if fragment.attribute and f".{fragment.attribute}(" in shape:
                continue
            positions = list(chain_positions) + (
                internal_positions if internal else []
            )
            if shape.endswith((")", "{name}")):
                positions.append(len(shape))
        else:
            positions = (
                [len(shape)] if shape.endswith((")", "{name}", "{number}")) else []
            )
        for position in positions:
            candidate = shape[:position] + fragment.shape + shape[position:]
            if candidate != shape:
                composed.setdefault(candidate, (_mold_from_shape(candidate), fragment))
    return tuple(composed.values())


def _swap_edits(stripped: str) -> list[tuple[int, int, str]]:
    """Boolean/comparison one-token flips as (start, end, replacement).

    Strings untouched; source position order, complement before boundary
    neighbour. Finite and donor-free, unlike fragment insertions.
    """
    string_spans = [
        (match.start(), match.end())
        for match in _TOKEN.finditer(stripped)
        if match.lastgroup == "string"
    ]
    swaps: list[tuple[int, int, str]] = []
    for match in _TOKEN.finditer(stripped):
        if match.lastgroup == "name" and match.group() in ("True", "False"):
            flipped = "False" if match.group() == "True" else "True"
            swaps.append((match.start(), match.end(), flipped))
    for match in _COMPARISON.finditer(stripped):
        if any(begin <= match.start() < end for begin, end in string_spans):
            continue
        for replacement in _COMPARISON_SWAPS[match.group()]:
            swaps.append((match.start(), match.end(), replacement))
    return sorted(swaps)


def _swap_candidates(stripped: str) -> list[str]:
    return [
        stripped[:start] + replacement + stripped[end:]
        for start, end, replacement in _swap_edits(stripped)
    ]


_OPERATOR_NEGATION = re.compile(
    r"\b(not\s+in|is\s+not|in|is|and|or)\b")
_OPERATOR_NEGATION_FLIPS = {
    "in": "not in", "is": "is not", "and": "or", "or": "and",
}


def _operator_negation_candidates(stripped: str) -> list[str]:
    """Membership/identity/boolean negation neighbours of one line.

    ``in``<->``not in``, ``is``<->``is not``, ``and``<->``or``: finite,
    donor-free one-token flips the swap family (True/False, comparisons)
    does not generate. Strings untouched; a ``for x in y`` header flips
    to invalid syntax and is skipped without oracle cost, like other
    invalid instantiations. Source position order, capped per line.
    """
    string_spans = [
        (match.start(), match.end())
        for match in _TOKEN.finditer(stripped)
        if match.lastgroup == "string"
    ]
    candidates: list[str] = []
    for match in _OPERATOR_NEGATION.finditer(stripped):
        if any(begin <= match.start() < end for begin, end in string_spans):
            continue
        token = " ".join(match.group().split())
        flipped = _OPERATOR_NEGATION_FLIPS.get(
            token, "in" if token == "not in" else "is")
        candidates.append(
            stripped[: match.start()] + flipped + stripped[match.end():])
        if len(candidates) >= _MAX_OPERATOR_NEGATION_PER_LINE:
            break
    return candidates


_ARITHMETIC_FLIPS = {
    "+": "-", "-": "+", "*": "/", "/": "*", "//": "/", "%": "//",
    "**": "*", "+=": "-=", "-=": "+=", "*=": "/=", "/=": "*=",
    "//=": "/=", "%=": "//=", "**=": "*=",
}


def _arithmetic_candidates(stripped: str) -> list[str]:
    """Arithmetic-operator neighbours of one line (opt-in family).

    ``+``<->``-``, ``*``<->``/``, ``//``->``/``, ``%``->``//``,
    ``**``->``*`` and augmented forms, located via AST BinOp/AugAssign
    operand spans so unary signs and strings are never touched.
    Source position order, capped per line; verifier decides.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp):
            left, right = node.left, node.right
        elif isinstance(node, ast.AugAssign):
            left, right = node.target, node.value
        else:
            continue
        if left.end_col_offset is None or right.col_offset is None:
            continue
        if left.end_lineno != right.lineno:
            continue
        begin, end = left.end_col_offset - offset, right.col_offset - offset
        if not 0 <= begin < end <= len(stripped):
            continue
        gap = stripped[begin:end]
        flipped = _ARITHMETIC_FLIPS.get(gap.strip())
        if flipped is None:
            continue
        start = begin + (len(gap) - len(gap.lstrip()))
        edits.append((start, start + len(gap.strip()), flipped))
    candidates: list[str] = []
    for start, end, flipped in sorted(set(edits)):
        candidate = stripped[:start] + flipped + stripped[end:]
        if candidate != stripped and candidate not in candidates:
            candidates.append(candidate)
        if len(candidates) >= _MAX_ARITHMETIC_PER_LINE:
            break
    return candidates

_NONCOMMUTATIVE = (ast.Sub, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
                   ast.LShift, ast.RShift)


def _transposition_candidates(stripped: str) -> list[str]:
    """Operand/argument transposition neighbours of one line (opt-in).

    Swaps adjacent positional call arguments (``f(a, b)`` -> ``f(b, a)``)
    or the operands of a non-commutative ``BinOp`` (``a - b`` -> ``b - a``);
    commutative ops are excluded (equivalent, dedup would skip them) and
    starred arguments are never moved. Every token is preserved, only
    order changes; AST spans keep strings untouched. Source position
    order, capped per line; verifier decides.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    pairs: list[tuple[ast.expr, ast.expr]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            pairs.extend(
                (a, b) for a, b in zip(node.args, node.args[1:])
                if not isinstance(a, ast.Starred)
                and not isinstance(b, ast.Starred))
        elif isinstance(node, ast.BinOp) and isinstance(
                node.op, _NONCOMMUTATIVE):
            pairs.append((node.left, node.right))
    candidates: list[str] = []
    seen: set[str] = set()
    spans = []
    for left, right in pairs:
        if (left.end_col_offset is None or right.end_col_offset is None
                or left.lineno != right.lineno
                or left.end_lineno != right.end_lineno):
            continue
        begin, mid_l = left.col_offset - offset, left.end_col_offset - offset
        mid_r, end = right.col_offset - offset, right.end_col_offset - offset
        if not 0 <= begin < mid_l <= mid_r < end <= len(stripped):
            continue
        if stripped[begin:mid_l] == stripped[mid_r:end]:
            continue
        spans.append((begin, mid_l, mid_r, end))
    for begin, mid_l, mid_r, end in sorted(set(spans)):
        candidate = (stripped[:begin] + stripped[mid_r:end]
                     + stripped[mid_l:mid_r] + stripped[begin:mid_l]
                     + stripped[end:])
        if candidate != stripped and candidate not in seen:
            seen.add(candidate)
            candidates.append(candidate)
        if len(candidates) >= _MAX_TRANSPOSITION_PER_LINE:
            break
    return candidates


def _off_by_one_candidates(stripped: str) -> list[str]:
    """Integer off-by-one neighbours of one line (opt-in).

    Each int literal (never bool/float/str, AST spans keep strings
    untouched) also gets ``n + 1`` then ``n - 1``: index/slice/limit/
    cap boundary defects are finite, donor-free one-token neighbours
    no existing family generates. Source position order, capped per
    line; verifier decides.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    spans = sorted({
        (node.col_offset - offset, node.end_col_offset - offset, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, int)
        and not isinstance(node.value, bool)
        and node.end_col_offset is not None
        and node.lineno == node.end_lineno
        and 0 <= node.col_offset - offset < node.end_col_offset - offset
        <= len(stripped)
    })
    candidates: list[str] = []
    for begin, end, value in spans:
        for delta in (1, -1):
            candidate = (stripped[:begin] + str(value + delta)
                         + stripped[end:])
            if candidate != stripped and candidate not in candidates:
                candidates.append(candidate)
            if len(candidates) >= _MAX_OFF_BY_ONE_PER_LINE:
                return candidates
    return candidates


def _not_toggle_candidates(stripped: str) -> list[str]:
    """Unary-``not`` toggle neighbours of one line (opt-in).

    Removes an existing ``not`` (``not x`` -> ``x``) or inserts
    ``not (expr)`` around an if/while/ifexp test, return value or
    assign value. AST spans keep strings untouched; source position
    order, cap 1/line; verifier decides.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            begin = node.col_offset - offset
            end = node.operand.col_offset - offset
            if node.lineno == node.operand.lineno and 0 <= begin < end:
                edits.append((begin, end, ""))
        elif isinstance(node, (ast.If, ast.While, ast.IfExp)):
            expr = node.test
            if not (isinstance(expr, ast.UnaryOp)
                    and isinstance(expr.op, ast.Not)):
                edits.append((expr.col_offset - offset,
                              expr.col_offset - offset, "not ("))
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ")"))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            if expr is not None and not (
                    isinstance(expr, ast.UnaryOp)
                    and isinstance(expr.op, ast.Not)):
                edits.append((expr.col_offset - offset,
                              expr.col_offset - offset, "not ("))
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ")"))
    # Insertion pairs share a position with nothing else; apply the
    # earliest edit group only (cap 1/line): a removal, or one insert
    # pair (open+close at distinct positions).
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= len(stripped)
                    and 0 <= e[1] <= len(stripped)})
    if not edits:
        return []
    first = edits[0]
    group = [first]
    if first[2] == "not (":
        group += [e for e in edits[1:] if e[2] == ")"][:1]
        if len(group) < 2:
            return []
    candidate = stripped
    for begin, end, text in sorted(group, reverse=True):
        candidate = candidate[:begin] + text + candidate[end:]
    return [candidate] if candidate != stripped else []


def _antonym_candidates(stripped: str) -> list[str]:
    """Antonym callable-identity neighbours of one line (opt-in).

    First Call whose func is a Name/Attribute in ``_ANTONYM_CALLS``
    gets the antonym (cap 1/line, source order); AST spans keep
    strings/comments untouched; verifier decides.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    spans = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id in _ANTONYM_CALLS:
            begin, end, name = func.col_offset, func.end_col_offset, func.id
        elif isinstance(func, ast.Attribute) and func.attr in _ANTONYM_CALLS:
            end, name = func.end_col_offset, func.attr
            begin = end - len(name) if end is not None else None
        else:
            continue
        if (begin is not None and end is not None
                and func.lineno == func.end_lineno
                and 0 <= begin - offset < end - offset <= len(stripped)
                and stripped[begin - offset:end - offset] == name):
            spans.append((begin - offset, end - offset, name))
    if not spans:
        return []
    begin, end, name = min(spans)
    candidate = stripped[:begin] + _ANTONYM_CALLS[name] + stripped[end:]
    return [candidate] if candidate != stripped else []


def _sign_toggle_candidates(stripped: str) -> list[str]:
    """Sign-toggle neighbours of one line (opt-in).

    Removes an existing unary ``-`` or inserts ``-(expr)`` around a
    return/assign value that looks numeric (BinOp/Call/Name/Attribute/
    Subscript/numeric constant, not bool/str/None/comparison). AST
    spans keep strings untouched; source order, cap 1/line.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            begin = node.col_offset - offset
            end = node.operand.col_offset - offset
            if node.lineno == node.operand.lineno and 0 <= begin < end:
                edits.append((begin, end, ""))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            numeric = isinstance(expr, (ast.BinOp, ast.Call, ast.Name,
                                        ast.Attribute, ast.Subscript)) or (
                isinstance(expr, ast.Constant)
                and isinstance(expr.value, (int, float))
                and not isinstance(expr.value, bool))
            if expr is not None and numeric and not (
                    isinstance(expr, ast.UnaryOp)
                    and isinstance(expr.op, ast.USub)):
                edits.append((expr.col_offset - offset,
                              expr.col_offset - offset, "-("))
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ")"))
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= len(stripped)
                    and 0 <= e[1] <= len(stripped)})
    if not edits:
        return []
    first = edits[0]
    group = [first]
    if first[2] == "-(":
        group += [e for e in edits[1:] if e[2] == ")"][:1]
        if len(group) < 2:
            return []
    candidate = stripped
    for begin, end, text in sorted(group, reverse=True):
        candidate = candidate[:begin] + text + candidate[end:]
    return [candidate] if candidate != stripped else []

def _index_toggle_candidates(stripped: str) -> list[str]:
    """Index-toggle neighbours of one line (opt-in).

    Earliest of: subscript index ``0``<->``-1``, removal of a bare
    ``[::-1]`` slice, or appending ``[::-1]`` to a return/assign
    Name/Attribute/Subscript/Call value. AST spans, cap 1/line.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and node.lineno == node.end_lineno:
            sl = node.slice
            if (isinstance(sl, ast.Slice) and sl.lower is None
                    and sl.upper is None and isinstance(sl.step, ast.UnaryOp)
                    and isinstance(sl.step.op, ast.USub)
                    and isinstance(sl.step.operand, ast.Constant)
                    and sl.step.operand.value == 1):
                begin = node.value.end_col_offset - offset
                edits.append((begin, node.end_col_offset - offset, ""))
            elif isinstance(sl, ast.Constant) and sl.value == 0 \
                    and not isinstance(sl.value, bool):
                edits.append((sl.col_offset - offset,
                              sl.end_col_offset - offset, "-1"))
            elif (isinstance(sl, ast.UnaryOp) and isinstance(sl.op, ast.USub)
                    and isinstance(sl.operand, ast.Constant)
                    and sl.operand.value == 1):
                edits.append((sl.col_offset - offset,
                              sl.end_col_offset - offset, "0"))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            if isinstance(expr, (ast.Name, ast.Attribute, ast.Subscript,
                                 ast.Call)) and expr.end_lineno == expr.lineno:
                at = expr.end_col_offset - offset
                edits.append((at, at, "[::-1]"))
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= e[1] <= len(stripped)})
    if not edits:
        return []
    begin, end, text = edits[0]
    candidate = stripped[:begin] + text + stripped[end:]
    return [candidate] if candidate != stripped else []

def _sorted_toggle_candidates(stripped: str) -> list[str]:
    """Sorted-toggle neighbours of one line (opt-in).

    Earliest of: unwrapping a bare ``sorted(expr)`` call (single
    positional arg, no keywords) anywhere on the line, or wrapping a
    return/assign Name/Attribute/Subscript/Call/comprehension value
    in ``sorted(...)``. AST spans, cap 1/line.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "sorted" and len(node.args) == 1
                and not node.keywords and node.lineno == node.end_lineno):
            arg = node.args[0]
            edits.append((node.col_offset - offset,
                          arg.col_offset - offset, ""))
            edits.append((arg.end_col_offset - offset,
                          node.end_col_offset - offset, ""))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            if isinstance(expr, (ast.Name, ast.Attribute, ast.Subscript,
                                 ast.Call, ast.ListComp, ast.SetComp,
                                 ast.GeneratorExp)) and not (
                    isinstance(expr, ast.Call)
                    and isinstance(expr.func, ast.Name)
                    and expr.func.id == "sorted") \
                    and expr.end_lineno == expr.lineno:
                edits.append((expr.col_offset - offset,
                              expr.col_offset - offset, "sorted("))
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ")"))
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= e[1] <= len(stripped)})
    if not edits:
        return []
    first = edits[0]
    group = [first]
    partner = ")" if first[2] == "sorted(" else ""
    if first[2] in ("sorted(", ""):
        group += [e for e in edits[1:] if e[2] == partner][:1]
        if len(group) < 2:
            return []
    candidate = stripped
    for begin, end, text in sorted(group, reverse=True):
        candidate = candidate[:begin] + text + candidate[end:]
    return [candidate] if candidate != stripped else []



def _ternary_swap_candidates(stripped: str) -> list[str]:
    """Ternary-swap neighbour of one line (opt-in).

    Swap body/orelse source segments of the outermost single-line
    ``IfExp`` (``a if c else b`` -> ``b if c else a``). AST spans,
    cap 1/line; identical branches yield no candidate.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    nodes = [n for n in ast.walk(tree)
             if isinstance(n, ast.IfExp) and n.lineno == n.end_lineno]
    if not nodes:
        return []
    node = min(nodes, key=lambda n: (n.col_offset, -n.end_col_offset))
    body = stripped[node.body.col_offset - offset:
                    node.body.end_col_offset - offset]
    orelse = stripped[node.orelse.col_offset - offset:
                      node.orelse.end_col_offset - offset]
    if not body or not orelse or body == orelse:
        return []
    candidate = (stripped[:node.body.col_offset - offset] + orelse
                 + stripped[node.body.end_col_offset - offset:
                            node.orelse.col_offset - offset] + body
                 + stripped[node.orelse.end_col_offset - offset:])
    return [candidate] if candidate != stripped else []


def _len_toggle_candidates(stripped: str) -> list[str]:
    """Len-toggle neighbours of one line (opt-in).

    Earliest of: unwrapping a bare ``len(expr)`` call (single
    positional arg, no keywords) anywhere on the line, or wrapping a
    return/assign Name/Attribute/Subscript/Call value in ``len(...)``.
    AST spans, cap 1/line.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "len" and len(node.args) == 1
                and not node.keywords and node.lineno == node.end_lineno):
            arg = node.args[0]
            edits.append((node.col_offset - offset,
                          arg.col_offset - offset, ""))
            edits.append((arg.end_col_offset - offset,
                          node.end_col_offset - offset, ""))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            if isinstance(expr, (ast.Name, ast.Attribute, ast.Subscript,
                                 ast.Call)) and not (
                    isinstance(expr, ast.Call)
                    and isinstance(expr.func, ast.Name)
                    and expr.func.id == "len") \
                    and expr.end_lineno == expr.lineno:
                edits.append((expr.col_offset - offset,
                              expr.col_offset - offset, "len("))
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ")"))
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= e[1] <= len(stripped)})
    if not edits:
        return []
    first = edits[0]
    group = [first]
    partner = ")" if first[2] == "len(" else ""
    if first[2] in ("len(", ""):
        group += [e for e in edits[1:] if e[2] == partner][:1]
        if len(group) < 2:
            return []
    candidate = stripped
    for begin, end, text in sorted(group, reverse=True):
        candidate = candidate[:begin] + text + candidate[end:]
    return [candidate] if candidate != stripped else []

def _abs_toggle_candidates(stripped: str) -> list[str]:
    """Abs-toggle neighbours of one line (opt-in).

    Earliest of: unwrapping a bare ``abs(expr)`` call (single
    positional arg, no keywords) anywhere on the line, or wrapping a
    numeric-looking return/assign value (BinOp/Call/Name/Attribute/
    Subscript/numeric constant, not bool/str/None/comparison) in
    ``abs(...)``. AST spans, cap 1/line.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "abs" and len(node.args) == 1
                and not node.keywords and node.lineno == node.end_lineno):
            arg = node.args[0]
            edits.append((node.col_offset - offset,
                          arg.col_offset - offset, ""))
            edits.append((arg.end_col_offset - offset,
                          node.end_col_offset - offset, ""))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            numeric = isinstance(expr, (ast.BinOp, ast.Call, ast.Name,
                                        ast.Attribute, ast.Subscript)) or (
                isinstance(expr, ast.Constant)
                and isinstance(expr.value, (int, float))
                and not isinstance(expr.value, bool))
            if expr is not None and numeric and not (
                    isinstance(expr, ast.Call)
                    and isinstance(expr.func, ast.Name)
                    and expr.func.id == "abs") \
                    and expr.end_lineno == expr.lineno:
                edits.append((expr.col_offset - offset,
                              expr.col_offset - offset, "abs("))
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ")"))
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= e[1] <= len(stripped)})
    if not edits:
        return []
    first = edits[0]
    group = [first]
    partner = ")" if first[2] == "abs(" else ""
    if first[2] in ("abs(", ""):
        group += [e for e in edits[1:] if e[2] == partner][:1]
        if len(group) < 2:
            return []
    candidate = stripped
    for begin, end, text in sorted(group, reverse=True):
        candidate = candidate[:begin] + text + candidate[end:]
    return [candidate] if candidate != stripped else []

def _round_toggle_candidates(stripped: str) -> list[str]:
    """Round-toggle neighbours of one line (opt-in).

    Earliest of: unwrapping a bare ``round(expr)``/``round(expr, n)``
    call (one/two positional args, no keywords) anywhere on the line,
    or wrapping a numeric-looking return/assign value (BinOp/Call/
    Name/Attribute/Subscript/numeric constant, not bool/str/None/
    comparison) in ``round(...)``. AST spans, cap 1/line.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "round" and 1 <= len(node.args) <= 2
                and not node.keywords and node.lineno == node.end_lineno):
            arg = node.args[0]
            edits.append((node.col_offset - offset,
                          arg.col_offset - offset, ""))
            edits.append((arg.end_col_offset - offset,
                          node.end_col_offset - offset, ""))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            numeric = isinstance(expr, (ast.BinOp, ast.Call, ast.Name,
                                        ast.Attribute, ast.Subscript)) or (
                isinstance(expr, ast.Constant)
                and isinstance(expr.value, (int, float))
                and not isinstance(expr.value, bool))
            if expr is not None and numeric and not (
                    isinstance(expr, ast.Call)
                    and isinstance(expr.func, ast.Name)
                    and expr.func.id == "round") \
                    and expr.end_lineno == expr.lineno:
                edits.append((expr.col_offset - offset,
                              expr.col_offset - offset, "round("))
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ")"))
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= e[1] <= len(stripped)})
    if not edits:
        return []
    first = edits[0]
    group = [first]
    partner = ")" if first[2] == "round(" else ""
    if first[2] in ("round(", ""):
        group += [e for e in edits[1:] if e[2] == partner][:1]
        if len(group) < 2:
            return []
    candidate = stripped
    for begin, end, text in sorted(group, reverse=True):
        candidate = candidate[:begin] + text + candidate[end:]
    return [candidate] if candidate != stripped else []

def _strip_toggle_candidates(stripped: str) -> list[str]:
    """Strip-toggle neighbours of one line (opt-in).

    Earliest of: removing a no-arg ``.strip()`` method call anywhere
    on the line (``expr.strip()`` -> ``expr``, chains included), or
    appending ``.strip()`` to a return/assign Name/Attribute/
    Subscript/Call/str-constant value not already ending in
    ``.strip()``. AST spans, cap 1/line.
    """
    offset, tree = 0, None
    for text, shift in ((stripped, 0),
                        (stripped + "\n    pass", 0),
                        (f"({stripped.rstrip(',')})", 1)):
        try:
            tree, offset = ast.parse(text), shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "strip" and not node.args
                and not node.keywords
                and node.lineno == node.end_lineno):
            receiver = node.func.value
            edits.append((receiver.end_col_offset - offset,
                          node.end_col_offset - offset, ""))
        elif isinstance(node, (ast.Return, ast.Assign, ast.AnnAssign)):
            expr = node.value
            text_like = isinstance(
                expr, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)) or (
                isinstance(expr, ast.Constant)
                and isinstance(expr.value, str))
            already = (isinstance(expr, ast.Call)
                       and isinstance(expr.func, ast.Attribute)
                       and expr.func.attr == "strip")
            if expr is not None and text_like and not already \
                    and expr.end_lineno == expr.lineno:
                edits.append((expr.end_col_offset - offset,
                              expr.end_col_offset - offset, ".strip()"))
    edits = sorted({e for e in edits
                    if 0 <= e[0] <= e[1] <= len(stripped)})
    if not edits:
        return []
    begin, end, text = edits[0]
    candidate = stripped[:begin] + text + stripped[end:]
    return [candidate] if candidate != stripped else []


def _none_default_candidates(stripped: str) -> list[str]:
    """Anchored None-default toggle neighbours of one line.

    ``a or b`` -> ``a if a is not None else b`` (a falsy-but-valid
    ``a`` -- ``0``, ``''`` -- must not fall through to the default),
    and the inverse for an existing ``is None`` conditional. Only a
    call-free left operand (name, attribute, subscript) is duplicated
    into the test, so no call is evaluated twice; every other token
    stays verbatim. Bounded and deterministic; the verifier decides.
    """
    try:
        tree = ast.parse(stripped)
    except SyntaxError:
        return []

    def segment(node: ast.AST) -> str | None:
        start = getattr(node, "col_offset", None)
        end = getattr(node, "end_col_offset", None)
        if start is None or end is None or not 0 <= start < end <= len(stripped):
            return None
        return stripped[start:end]

    def pure(node: ast.AST) -> bool:
        return isinstance(node, (ast.Name, ast.Attribute, ast.Subscript)) and not any(
            isinstance(child, ast.Call) for child in ast.walk(node)
        )

    rendered: list[str] = []
    seen: set[str] = set()

    def add(node: ast.AST, replacement: str) -> None:
        found = segment(node)
        if found is None:
            return
        start = node.col_offset  # type: ignore[attr-defined]
        candidate = stripped[:start] + replacement + stripped[start + len(found) :]
        if candidate != stripped and candidate not in seen:
            seen.add(candidate)
            rendered.append(candidate)

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.BoolOp)
            and isinstance(node.op, ast.Or)
            and len(node.values) == 2
            and pure(node.values[0])
        ):
            left, right = segment(node.values[0]), segment(node.values[1])
            if left is not None and right is not None:
                add(node, f"({left} if {left} is not None else {right})")
        elif isinstance(node, ast.IfExp) and isinstance(node.test, ast.Compare):
            test = node.test
            if (
                len(test.ops) == 1
                and isinstance(test.ops[0], (ast.Is, ast.IsNot))
                and len(test.comparators) == 1
                and isinstance(test.comparators[0], ast.Constant)
                and test.comparators[0].value is None
                and pure(test.left)
            ):
                checked = segment(test.left)
                body, orelse = segment(node.body), segment(node.orelse)
                if checked is None or body is None or orelse is None:
                    continue
                # ``a if a is not None else b`` / ``b if a is None else a``
                # both toggle back to the ``or``-default form.
                if isinstance(test.ops[0], ast.IsNot) and body == checked:
                    add(node, f"({checked} or {orelse})")
                elif isinstance(test.ops[0], ast.Is) and orelse == checked:
                    add(node, f"({checked} or {body})")
    return rendered[:_MAX_NONE_DEFAULT_PER_LINE]


def _deletion_candidates(stripped: str) -> list[str]:
    """Anchored subexpression-deletion neighbours of one line.

    Exactly one subexpression is deleted and every other token stays
    verbatim: a ``BoolOp``/``BinOp``/comparison operand (``A and B``
    -> ``(B)``), a unary operator (``not X`` -> ``(X)``), an
    ``IfExp`` branch, a call argument/keyword, a single-argument
    call wrapper (``tuple(argv)`` -> ``(argv)``), a collection
    element or dict entry, an attribute (``x.attr`` -> ``(x)``) or
    a subscript (``argv[:n]`` -> ``(argv)``, the exact-membership
    simplification). Larger deletions rank first (simplification is
    the prior), then source position. Bounded and deterministic;
    the verifier decides.
    """
    offset = 0
    tree: ast.Module | None = None
    attempts = [(stripped, 0)]
    if stripped.endswith(":"):
        attempts.append((stripped + "\n    pass", 0))
    attempts.append((f"({stripped.rstrip(',')})", 1))
    for text, shift in attempts:
        try:
            tree = ast.parse(text)
            offset = shift
            break
        except SyntaxError:
            continue
    if tree is None or not tree.body:
        return []

    def span(node: ast.AST) -> tuple[int, int] | None:
        start = getattr(node, "col_offset", None)
        end = getattr(node, "end_col_offset", None)
        if start is None or end is None:
            return None
        start, end = start - offset, end - offset
        return (start, end) if 0 <= start < end <= len(stripped) else None

    def segment(node: ast.AST) -> str | None:
        found = span(node)
        return None if found is None else stripped[found[0] : found[1]]

    edits: list[tuple[int, int, str]] = []
    seen: set[tuple[int, int, str]] = set()

    def add(node: ast.AST, replacement: str) -> None:
        found = span(node)
        if found is None or not replacement:
            return
        key = (found[0], found[1], replacement)
        if key not in seen:
            seen.add(key)
            edits.append(key)

    def keep(node: ast.AST, replacement_node: ast.AST) -> None:
        text = segment(replacement_node)
        if text is not None:
            add(node, f"({text})")

    for node in ast.walk(tree):
        if isinstance(node, ast.BoolOp):
            joiner = " and " if isinstance(node.op, ast.And) else " or "
            for index in range(len(node.values)):
                rest = [segment(v) for j, v in enumerate(node.values) if j != index]
                if all(part is not None for part in rest):
                    add(node, "(" + joiner.join(rest) + ")")  # type: ignore[arg-type]
        elif isinstance(node, ast.BinOp):
            keep(node, node.left)
            keep(node, node.right)
        elif isinstance(node, ast.Compare):
            keep(node, node.left)
            for comparator in node.comparators:
                keep(node, comparator)
        elif isinstance(node, ast.UnaryOp):
            keep(node, node.operand)
        elif isinstance(node, ast.IfExp):
            keep(node, node.body)
            keep(node, node.orelse)
        elif isinstance(node, (ast.Starred, ast.Await)):
            keep(node, node.value)
        elif isinstance(node, ast.Attribute):
            keep(node, node.value)
        elif isinstance(node, ast.Subscript):
            keep(node, node.value)
        elif isinstance(node, ast.Call):
            func_text = segment(node.func)
            parts = [segment(arg) for arg in node.args]
            parts += [
                f"{kw.arg}={segment(kw.value)}" if kw.arg else f"**{segment(kw.value)}"
                for kw in node.keywords
            ]
            if func_text is not None and all(part is not None for part in parts):
                for index in range(len(parts)):
                    rest = [part for j, part in enumerate(parts) if j != index]
                    add(node, f"{func_text}({', '.join(rest)})")  # type: ignore[arg-type]
            if len(node.args) == 1 and not node.keywords:
                keep(node, node.args[0])  # unwrap the wrapper call
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            parts = [segment(elt) for elt in node.elts]
            if all(part is not None for part in parts):
                for index in range(len(parts)):
                    rest = [part for j, part in enumerate(parts) if j != index]
                    if isinstance(node, ast.List):
                        add(node, "[" + ", ".join(rest) + "]")  # type: ignore[arg-type]
                    elif isinstance(node, ast.Set):
                        add(node, "{" + ", ".join(rest) + "}" if rest else "set()")  # type: ignore[arg-type]
                    else:
                        suffix = "," if len(rest) == 1 else ""
                        add(node, "(" + ", ".join(rest) + suffix + ")")  # type: ignore[arg-type]
        elif isinstance(node, ast.Dict):
            parts = []
            for key, value in zip(node.keys, node.values, strict=True):
                value_text = segment(value)
                if value_text is None:
                    parts = None
                    break
                if key is None:
                    parts.append(f"**{value_text}")
                else:
                    key_text = segment(key)
                    if key_text is None:
                        parts = None
                        break
                    parts.append(f"{key_text}: {value_text}")
            if parts is not None:
                for index in range(len(parts)):
                    rest = [part for j, part in enumerate(parts) if j != index]
                    add(node, "{" + ", ".join(rest) + "}")

    # Larger deletions first: simplification is the prior being tested.
    edits.sort(key=lambda edit: (-((edit[1] - edit[0]) - len(edit[2])), edit[0], edit[2]))
    rendered: list[str] = []
    seen_lines: set[str] = set()
    for start, end, replacement in edits:
        candidate = stripped[:start] + replacement + stripped[end:]
        if candidate != stripped and candidate not in seen_lines:
            seen_lines.add(candidate)
            rendered.append(candidate)
            if len(rendered) >= _MAX_DELETION_EDITS_PER_LINE:
                break
    return rendered


def _literal_edit_candidates(
    stripped: str,
    test_strings: Sequence[str],
    test_numbers: Sequence[str],
) -> list[str]:
    """Anchored literal neighbours: escape, number and element edits.

    Three finite kinds, every other token verbatim: (1) escape variant of
    a string literal -- interpret one level of backslash escapes
    (``"\\\\n"`` -> ``'\\n'``) or double them, the JSONL-newline shape;
    (2) substitute a numeric literal with an oracle-assert number (the
    candidate-cap ``100`` -> ``500`` shape; assert numbers are the same
    disclosed specification signal as assert strings); (3) insert an
    assert literal as a new element of a list/tuple/set literal on the
    line, after each existing element then before the first (the missing
    ``"-p"`` flag shape), skipping values already present on the line.
    Order: escape variants, numeric substitutions value-major, element
    insertions value-major. Bounded and deterministic; verifier decides.
    """
    edits: list[tuple[int, int, str]] = []
    seen: set[tuple[int, int, str]] = set()

    def add(start: int, end: int, replacement: str) -> None:
        key = (start, end, replacement)
        if key not in seen:
            seen.add(key)
            edits.append(key)

    string_spans: list[tuple[int, int]] = []
    for match in _TOKEN.finditer(stripped):
        if match.lastgroup != "string":
            continue
        string_spans.append((match.start(), match.end()))
        try:
            value = ast.literal_eval(match.group())
        except (SyntaxError, ValueError):
            continue
        if not isinstance(value, str):
            continue
        if re.search(r"\\[ntr\\'\"]", value):
            try:
                decoded = value.encode("utf-8").decode("unicode_escape")
            except (UnicodeDecodeError, UnicodeEncodeError):
                decoded = value
            if decoded != value:
                add(match.start(), match.end(), repr(decoded))
        if re.search(r"[\n\t\r]", value):
            doubled = value.encode("unicode_escape").decode("ascii")
            add(match.start(), match.end(), repr(doubled))

    numbers = [
        match
        for match in _TOKEN.finditer(stripped)
        if match.lastgroup == "number"
        and not any(begin <= match.start() < end for begin, end in string_spans)
    ]
    for value in test_numbers[:_MAX_LITERAL_ASSERT_VALUES]:
        for match in numbers:
            if value != match.group():
                add(match.start(), match.end(), value)

    try:
        tree = ast.parse(stripped)
    except SyntaxError:
        tree = None
    if tree is not None:
        collections = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.List, ast.Tuple, ast.Set)) and node.elts
        ]
        present: set[object] = set()
        for match in _TOKEN.finditer(stripped):
            if match.lastgroup == "name":
                present.add(match.group())
            elif match.lastgroup in ("string", "number"):
                try:
                    present.add(ast.literal_eval(match.group()))
                except (SyntaxError, ValueError):
                    pass
        values = []
        for value in (
            list(test_strings[:_MAX_LITERAL_ASSERT_VALUES])
            + list(test_numbers[:_MAX_LITERAL_ASSERT_VALUES])
        ):
            try:
                parsed = ast.literal_eval(value)
            except (SyntaxError, ValueError):
                continue
            if parsed not in present:
                values.append(value)
        for value in values:
            parsed = ast.literal_eval(value)
            for node in collections:
                # Type-plausible insertion only: a collection of string
                # constants does not gain a numeric element (and vice
                # versa); mixed/unknown collections accept either.
                element_types = {
                    type(element.value)
                    for element in node.elts
                    if isinstance(element, ast.Constant)
                    and isinstance(element.value, (str, int, float))
                    and not isinstance(element.value, bool)
                }
                if element_types and type(parsed) not in element_types:
                    continue
                for element in node.elts:
                    if element.end_col_offset is not None:
                        add(
                            element.end_col_offset,
                            element.end_col_offset,
                            f", {value}",
                        )
                first = node.elts[0]
                add(first.col_offset, first.col_offset, f"{value}, ")

    rendered: list[str] = []
    seen_lines: set[str] = set()
    for start, end, replacement in edits:
        candidate = stripped[:start] + replacement + stripped[end:]
        if candidate != stripped and candidate not in seen_lines:
            seen_lines.add(candidate)
            rendered.append(candidate)
            if len(rendered) >= _MAX_LITERAL_EDITS_PER_LINE:
                break
    return rendered


def _scope_helpers(source: str) -> list[tuple[str, int, int]]:
    """One-argument helpers defined at target module level.

    Returns ``(name, first_line, last_line)`` in definition order
    (0-based lines), so the caller can exclude the function enclosing
    the line being repaired. Only helpers callable with exactly one
    positional argument qualify; imported names are not included
    because their arity is unknown from the target alone.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    helpers: list[tuple[str, int, int]] = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        args = node.args
        positional = list(args.posonlyargs) + list(args.args)
        required = len(positional) - len(args.defaults)
        if required > 1 or not positional:
            continue
        if any(default is None for default in args.kw_defaults):
            continue  # a required keyword-only argument cannot be supplied
        if node.name.startswith("__") and node.name.endswith("__"):
            continue
        helpers.append(
            (node.name, node.lineno - 1, (node.end_lineno or node.lineno) - 1)
        )
    return helpers[:_MAX_HELPERS]


def _helper_edits(
    stripped: str, helpers: Sequence[str]
) -> list[tuple[int, int, str]]:
    """Anchored in-scope helper-call neighbours of one line.

    Three finite forms, every other token verbatim: (1) wrap a
    subexpression in a helper call (``origin`` -> ``safe_origin(origin)``,
    smallest spans first); (2) replace a predicate (``BoolOp``/
    ``Compare``) or the whole statement expression with a helper call
    over a subexpression it contains (incomplete inline predicate ->
    ``_is_sensitive(Path(header_path))``); (3) normalise case on both
    sides of an ``endswith``/``startswith``/membership test, with
    ``lower`` then ``casefold``. Callees, attribute names, assignment
    and comprehension targets are never wrapped. Bounded and
    deterministic; the verifier decides.
    """
    offset = 0
    tree: ast.Module | None = None
    attempts = [(stripped, 0)]
    if stripped.endswith(":"):
        # if/while/for headers do not parse alone; a pass body keeps every
        # span in stripped-line coordinates (as in _deletion_candidates).
        # Without this, helper forms never acted on guard lines at all.
        attempts.append((stripped + "\n    pass", 0))
    attempts.append((f"({stripped.rstrip(',')})", 1))
    for text, shift in attempts:
        try:
            tree = ast.parse(text)
            offset = shift
            break
        except SyntaxError:
            continue
    if tree is None or not tree.body:
        return []

    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node

    def span(node: ast.AST) -> tuple[int, int] | None:
        start = getattr(node, "col_offset", None)
        end = getattr(node, "end_col_offset", None)
        if start is None or end is None:
            return None
        return start - offset, end - offset

    def segment(node: ast.AST) -> str | None:
        found = span(node)
        if found is None or found[0] < 0:
            return None
        return stripped[found[0] : found[1]]

    def wrappable(node: ast.AST) -> bool:
        if not isinstance(
            node,
            (
                ast.Name,
                ast.Call,
                ast.Attribute,
                ast.Subscript,
                ast.BinOp,
                ast.BoolOp,
                ast.Compare,
                ast.IfExp,
            ),
        ):
            return False
        parent = parents.get(id(node))
        if isinstance(parent, ast.Call) and parent.func is node:
            return False  # callee: wrapping it changes the call itself
        if isinstance(parent, ast.Attribute) and parent.value is not node:
            return False
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            return False
        found = span(node)
        return found is not None and 0 <= found[0] < found[1] <= len(stripped)

    subexpressions = [node for node in ast.walk(tree) if wrappable(node)]
    subexpressions.sort(
        key=lambda node: (
            (span(node)[1] - span(node)[0]) if span(node) else 0,
            span(node)[0] if span(node) else 0,
        )
    )

    edits: list[tuple[int, int, str]] = []
    seen: set[tuple[int, int, str]] = set()

    def add(start: int, end: int, replacement: str) -> None:
        key = (start, end, replacement)
        if replacement != stripped[start:end] and key not in seen:
            seen.add(key)
            edits.append(key)

    # (1) Wrap a subexpression in a helper call.
    for helper in helpers:
        for node in subexpressions:
            text = segment(node)
            found = span(node)
            if text is None or found is None:
                continue
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == helper:
                    continue  # already wrapped in this helper
            add(found[0], found[1], f"{helper}({text})")

    # (2) Replace a predicate / whole expression with a helper call over
    # a subexpression it contains.
    statement = tree.body[0]
    wholes: list[ast.AST] = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.BoolOp, ast.Compare))
    ]
    if isinstance(statement, (ast.Return, ast.Expr, ast.Assign, ast.AnnAssign)):
        value = statement.value
        if value is not None and all(value is not whole for whole in wholes):
            wholes.append(value)
    # An inline attribute/call chain is also a whole a helper can replace
    # over a subexpression it contains (``ip_address(host).is_loopback``
    # -> ``_is_loopback_host(host)``: the helper encapsulates the chain).
    # Largest spans first; callees are not wholes (replacing one rewrites
    # the call itself, a different and noisier neighbour).
    chain_wholes = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.Attribute, ast.Call))
        and not (
            isinstance(parents.get(id(node)), ast.Call)
            and parents[id(node)].func is node  # type: ignore[attr-defined]
        )
        and all(node is not whole for whole in wholes)
    ]
    chain_wholes.sort(
        key=lambda node: -((span(node)[1] - span(node)[0]) if span(node) else 0)
    )
    wholes.extend(chain_wholes)
    for helper in helpers:
        for whole in wholes:
            whole_span = span(whole)
            if whole_span is None:
                continue
            for node in subexpressions:
                if node is whole:
                    continue
                node_span = span(node)
                text = segment(node)
                if node_span is None or text is None:
                    continue
                if whole_span[0] <= node_span[0] and node_span[1] <= whole_span[1]:
                    add(whole_span[0], whole_span[1], f"{helper}({text})")

    # (3) Normalise case on both sides of endswith/startswith/membership.
    for node in ast.walk(tree):
        forms: list[tuple[ast.AST, ast.AST, str]] = []
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("endswith", "startswith")
            and len(node.args) == 1
            and not node.keywords
            and isinstance(node.args[0], (ast.Name, ast.Attribute))
        ):
            forms.append((node.func.value, node.args[0], node.func.attr))
        elif (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and isinstance(node.ops[0], (ast.In, ast.NotIn))
            and isinstance(node.comparators[0], (ast.Name, ast.Attribute))
        ):
            forms.append((node.left, node.comparators[0], "in"))
        for receiver, container, kind in forms:
            receiver_text = segment(receiver)
            container_text = segment(container)
            node_span = span(node)
            if receiver_text is None or container_text is None or node_span is None:
                continue
            if ".lower()" in receiver_text or ".casefold()" in receiver_text:
                continue
            for method in ("lower", "casefold"):
                if kind == "in":
                    negation = (
                        "not " if isinstance(node, ast.Compare)
                        and isinstance(node.ops[0], ast.NotIn) else ""
                    )
                    replacement = (
                        f"{receiver_text}.{method}() {negation}in "
                        f"{{item.{method}() for item in {container_text}}}"
                    )
                else:
                    replacement = (
                        f"{receiver_text}.{method}().{kind}("
                        f"tuple(item.{method}() for item in {container_text}))"
                    )
                add(node_span[0], node_span[1], replacement)

    return edits[:_MAX_HELPER_EDITS_PER_LINE]


def _helper_edit_candidates(stripped: str, helpers: Sequence[str]) -> list[str]:
    return [
        stripped[:start] + replacement + stripped[end:]
        for start, end, replacement in _helper_edits(stripped, helpers)
    ]


def _scope_helper_signatures(
    source: str,
) -> list[tuple[str, int, int, tuple[str, ...], tuple[str, ...]]]:
    """Multi-argument / required-keyword helpers defined in the target.

    The complement of ``_scope_helpers``: module-level helpers the
    one-argument stream excludes by construction because they need
    two or more required positional arguments or a required
    keyword-only argument. Returns ``(name, first_line, last_line,
    required_positional_names, required_keyword_names)`` in
    definition order; imported callables are not included because
    their signature is unknown from the target alone.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    signatures: list[tuple[str, int, int, tuple[str, ...], tuple[str, ...]]] = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("__") and node.name.endswith("__"):
            continue
        args = node.args
        positional = list(args.posonlyargs) + list(args.args)
        required = positional[: len(positional) - len(args.defaults)]
        required_keywords = tuple(
            arg.arg
            for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True)
            if default is None
        )
        if len(required) <= 1 and not required_keywords:
            continue  # the one-argument helper stream already covers it
        signatures.append(
            (
                node.name,
                node.lineno - 1,
                (node.end_lineno or node.lineno) - 1,
                tuple(arg.arg for arg in required),
                required_keywords,
            )
        )
    return signatures[:_MAX_HELPERS]


def _helper_signature_candidates(
    stripped: str,
    signatures: Sequence[tuple[str, tuple[str, ...], tuple[str, ...]]],
    scope_names: Sequence[str],
) -> list[str]:
    """Anchored full-signature helper-call neighbours of one line.

    A subexpression is wrapped in a call to a helper defined in the
    target whose signature needs more than one argument (point 14).
    Required parameters are filled deterministically from the
    signature itself: a parameter whose name is bound in scope takes
    that name, the first otherwise-unfilled positional parameter
    takes the wrapped subexpression, any further unfilled positional
    parameter and any required keyword with no in-scope name take
    the neutral ``''``. Callees, attribute names, assignment and
    comprehension targets are never wrapped; smallest subexpressions
    first, one filling per (helper, subexpression), bounded and
    deterministic; the verifier decides.
    """
    if not signatures:
        return []
    offset = 0
    tree: ast.Module | None = None
    for text, shift in ((stripped, 0), (f"({stripped.rstrip(',')})", 1)):
        try:
            tree = ast.parse(text)
            offset = shift
            break
        except SyntaxError:
            continue
    if tree is None or not tree.body:
        return []

    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node

    def span(node: ast.AST) -> tuple[int, int] | None:
        start = getattr(node, "col_offset", None)
        end = getattr(node, "end_col_offset", None)
        if start is None or end is None:
            return None
        start, end = start - offset, end - offset
        return (start, end) if 0 <= start < end <= len(stripped) else None

    def wrappable(node: ast.AST) -> bool:
        if not isinstance(
            node,
            (
                ast.Name,
                ast.Call,
                ast.Attribute,
                ast.Subscript,
                ast.BinOp,
                ast.BoolOp,
                ast.Compare,
                ast.IfExp,
            ),
        ):
            return False
        parent = parents.get(id(node))
        if isinstance(parent, ast.Call) and parent.func is node:
            return False
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            return False
        found = span(node)
        return found is not None and 0 <= found[0] < found[1] <= len(stripped)

    subexpressions = [node for node in ast.walk(tree) if wrappable(node)]
    subexpressions.sort(
        key=lambda node: (
            (span(node)[1] - span(node)[0]) if span(node) else 0,
            span(node)[0] if span(node) else 0,
        )
    )

    rendered: list[str] = []
    seen: set[str] = set()
    for helper, positional, keywords in signatures:
        for node in subexpressions:
            found = span(node)
            if found is None:
                continue
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == helper
            ):
                continue  # already a call to this helper
            text = stripped[found[0] : found[1]]
            used_wrapped = False
            parts: list[str] = []
            for param in positional:
                if param in scope_names:
                    parts.append(param)
                elif not used_wrapped:
                    parts.append(text)
                    used_wrapped = True
                else:
                    parts.append("''")
            for param in keywords:
                parts.append(f"{param}={param if param in scope_names else chr(39) * 2}")
            candidate = (
                stripped[: found[0]]
                + f"{helper}({', '.join(parts)})"
                + stripped[found[1] :]
            )
            if candidate != stripped and candidate not in seen:
                seen.add(candidate)
                rendered.append(candidate)
                if len(rendered) >= _MAX_HELPER_EDITS_PER_LINE:
                    return rendered
    return rendered


def _scope_constants(source: str) -> list[str]:
    """Module-level collection constants, in definition order.

    Only literal collections (or ``frozenset``/``set``/``tuple``/``list``
    of one) qualify: membership in them is the constant term a condition
    extension can add, and their contents are known from the target.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    constants: list[str] = []
    for node in tree.body:
        targets: list[ast.expr] = []
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            targets, value = list(node.targets), node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        if value is None:
            continue
        collection = isinstance(value, (ast.Set, ast.List, ast.Tuple, ast.Dict))
        if not collection and isinstance(value, ast.Call) and len(value.args) == 1:
            collection = (
                isinstance(value.func, ast.Name)
                and value.func.id in ("frozenset", "set", "tuple", "list")
                and isinstance(value.args[0], (ast.Set, ast.List, ast.Tuple))
            )
        if not collection:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and not (
                target.id.startswith("__") and target.id.endswith("__")
            ):
                constants.append(target.id)
    return constants[:_MAX_EXTENSION_CONSTANTS]


def _scope_names(source: str, line_index: int) -> list[str]:
    """Names bound in scope at ``line_index``, most recently bound first.

    Parameters and assignments of the enclosing function (plus
    module-level assignments before the line); comprehension targets
    are not in the enclosing scope and are excluded. Recency is the
    locality prior: a name bound just above a guard is its likeliest
    missing subject. Only names bound at or before the line qualify.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    bound: dict[str, int] = {}

    def record(target: ast.expr, lineno: int) -> None:
        if isinstance(target, ast.Name):
            bound[target.id] = max(bound.get(target.id, -1), lineno)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                record(elt, lineno)

    def scan(node: ast.AST, *, module: bool) -> None:
        # The node itself counts: scanning a function-body statement
        # directly must record its own bind (a top-level ``for dim``
        # or ``elements = 1``), not only binds nested inside it.
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if module:
                bound[node.name] = node.lineno - 1
            return  # nested bodies bind their own scope
        if isinstance(node, ast.Assign):
            for target in node.targets:
                record(target, node.lineno - 1)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.For)):
            record(node.target, node.lineno - 1)
        for child in ast.iter_child_nodes(node):
            scan(child, module=module and isinstance(node, ast.Module))

    scan(tree, module=True)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
            node.lineno - 1 <= line_index <= (node.end_lineno or node.lineno) - 1
        ):
            args = node.args
            for arg in (
                list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)
            ):
                bound[arg.arg] = node.lineno - 1
            if args.vararg is not None:
                bound[args.vararg.arg] = node.lineno - 1
            if args.kwarg is not None:
                bound[args.kwarg.arg] = node.lineno - 1
            for statement in node.body:
                scan(statement, module=False)
    names = [name for name, line in bound.items() if line <= line_index]
    return sorted(names, key=lambda name: (-bound[name], name))


def _condition_extension_candidates(
    stripped: str,
    helpers: Sequence[str],
    constants: Sequence[str],
    scope_names: Sequence[str],
) -> list[str]:
    """Anchored condition-extension neighbours of one line.

    An existing predicate (``if``/``while``/conditional test, a returned
    or assigned ``BoolOp``/comparison/``any``/``all``/``not``, or a
    ``BoolOp``/comparison subexpression) gains one added disjunct or
    conjunct, or a pair under one connective: ``P`` -> ``(P or
    helper(x))``, ``(P and x not in CONST)``, ``(P or h1(x) or
    h2(x))``. Terms use only in-scope material -- one-argument helpers
    defined in the target, module-level collection constants, and
    arguments that are scope names (recency order) or predicate
    subexpressions; negated terms rank behind positive ones. A term
    already present in the line is never re-added. Singles and pairs
    compete in diagonal order (sum of term ranks, ``or`` before
    ``and``), bounded and deterministic; the verifier decides.
    """
    offset = 0
    tree: ast.Module | None = None
    attempts = [(stripped, 0)]
    if stripped.endswith(":"):
        attempts.append((stripped + "\n    pass", 0))
    attempts.append((f"({stripped.rstrip(',')})", 1))
    for text, shift in attempts:
        try:
            tree = ast.parse(text)
            offset = shift
            break
        except SyntaxError:
            continue
    if tree is None or not tree.body:
        return []

    def span(node: ast.AST) -> tuple[int, int] | None:
        start = getattr(node, "col_offset", None)
        end = getattr(node, "end_col_offset", None)
        if start is None or end is None:
            return None
        start, end = start - offset, end - offset
        return (start, end) if 0 <= start < end <= len(stripped) else None

    def segment(node: ast.AST) -> str | None:
        found = span(node)
        return None if found is None else stripped[found[0] : found[1]]

    def predicate(node: ast.expr) -> bool:
        if isinstance(node, (ast.BoolOp, ast.Compare)):
            return True
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return True
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("any", "all")
        )

    predicates: list[ast.expr] = []
    statement = tree.body[0]
    if isinstance(statement, (ast.If, ast.While)):
        predicates.append(statement.test)
    elif isinstance(statement, (ast.Return, ast.Assign, ast.AnnAssign)):
        value = statement.value
        if value is not None and predicate(value):
            predicates.append(value)
    for node in ast.walk(tree):
        if isinstance(node, (ast.BoolOp, ast.Compare, ast.IfExp)):
            candidate = node.test if isinstance(node, ast.IfExp) else node
            if all(candidate is not found for found in predicates):
                predicates.append(candidate)
        elif isinstance(node, ast.comprehension):
            for clause in node.ifs:
                if all(clause is not found for found in predicates):
                    predicates.append(clause)
    predicates = [
        node
        for node in predicates
        if span(node) is not None
        and not (isinstance(node, ast.Constant) and isinstance(node.value, bool))
    ]
    # Outermost predicates only: extending a predicate nested inside
    # another (the comparison inside ``any(... for ...)``, a compare
    # inside a BoolOp) with a term that cannot mention the comprehension
    # target is a near-duplicate of extending the outer predicate, and
    # the duplicates dilute the finite stream before the pair form.
    spans = [span(node) for node in predicates]
    predicates = [
        node
        for node, found in zip(predicates, spans, strict=True)
        if found is not None
        and not any(
            other is not None
            and other != found
            and other[0] <= found[0]
            and found[1] <= other[1]
            for other in spans
        )
    ]
    if not predicates:
        return []

    comprehension_targets = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.comprehension)
        for target in ast.walk(node.target)
        if isinstance(target, ast.Name)
    }
    arguments: list[str] = []
    for name in scope_names:
        if name not in arguments and name not in helpers and name not in constants:
            arguments.append(name)
    for node in predicates:
        for child in ast.walk(node):
            if isinstance(child, (ast.Name, ast.Attribute, ast.Subscript)) and not any(
                isinstance(part, ast.Call) for part in ast.walk(child)
            ):
                text = segment(child)
                if (
                    text is not None
                    and text not in arguments
                    and text not in helpers
                    and text not in constants
                    and text not in comprehension_targets
                ):
                    arguments.append(text)
    arguments = arguments[:_MAX_EXTENSION_ARGS]

    positive: list[str] = []
    for argument in arguments:
        for helper in helpers:
            positive.append(f"{helper}({argument})")
        for constant in constants:
            positive.append(f"{argument} in {constant}")
    positive = [term for term in positive if term not in stripped]
    # Type-guard terms (declared calibration on the held-out r13
    # shape-types failure, research/slotfill README): a comparison
    # guard that admits bool/float/str operands is repaired by an
    # isinstance disjunct/conjunct, a form no helper/constant term
    # could express. Only comparison predicates gain them, only for
    # plain in-scope names, form-major order so the bool+int pair for
    # one argument stays diagonal-early.
    type_terms: list[str] = []
    if any(
        isinstance(node, ast.Compare)
        for node in predicates
        for node in ast.walk(node)
    ):
        # Only comparison operands are plausible type-guard subjects;
        # guarding an unrelated scope name dilutes the finite stream.
        operand_names = {
            child.id
            for node in predicates
            for child in ast.walk(node)
            if isinstance(child, ast.Name)
        }
        plain = [
            a for a in arguments if a.isidentifier() and a in operand_names
        ]
        for form in (
            "isinstance({a}, bool)",
            "not isinstance({a}, int)",
            "not isinstance({a}, (tuple, list))",
            "isinstance({a}, str)",
        ):
            type_terms.extend(form.format(a=a) for a in plain)
        type_terms = [term for term in type_terms if term not in stripped]
    half = _MAX_EXTENSION_TERMS // 2
    terms = (
        positive[:half]
        + [f"not {term}" for term in positive[:half]]
        + type_terms
    )
    if not terms:
        return []

    # Diagonal order: a single term costs its rank, a pair the sum of
    # both ranks (the anchored-pair principle), ``or`` before ``and``.
    extensions: list[tuple[int, int, int, str]] = []
    for index, term in enumerate(terms):
        for connective, order in (("or", 0), ("and", 1)):
            extensions.append((index, order, index, f"{connective} {term}"))
    for first in range(len(terms)):
        for second in range(first + 1, len(terms)):
            if terms[second] == f"not {terms[first]}":
                continue
            for connective, order in (("or", 0), ("and", 1)):
                extensions.append(
                    (
                        first + second,
                        order,
                        first * len(terms) + second,
                        f"{connective} {terms[first]} {connective} {terms[second]}",
                    )
                )
    extensions.sort()

    rendered: list[str] = []
    seen: set[str] = set()
    for _cost, _order, _tie, extension in extensions:
        for node in predicates:
            found = span(node)
            text = segment(node)
            if found is None or text is None:
                continue
            forms = [f"({text} {extension})"]
            if "isinstance(" in extension and extension.startswith("or "):
                # A type guard appended after the comparison never
                # runs for the operand it rejects (``1 <= '2'`` raises
                # first); prepended, short-circuit protects it.
                forms.insert(0, f"({extension[3:]} or {text})")
            for form in forms:
                candidate = stripped[: found[0]] + form + stripped[found[1] :]
                if candidate != stripped and candidate not in seen:
                    seen.add(candidate)
                    rendered.append(candidate)
                    if len(rendered) >= _MAX_CONDITION_EXTENSION_PER_LINE:
                        return rendered
    return rendered

def _ingredient_candidates(
    stripped: str,
    constants: Sequence[str],
    scope_names: Sequence[str],
) -> list[str]:
    """Anchored in-scope ingredient-substitution neighbours of one line.

    One name/constant subexpression is replaced by an ingredient in
    scope: a bound name (recency order, bounded), a module collection
    constant, or a type-matched neutral literal. A pair form replaces
    two positions with the same neutral literal. Assignment targets,
    call callees, keyword names and attribute names are excluded;
    every other token stays verbatim. Singles compete in diagonal
    order (position rank + ingredient rank), pairs behind singles.
    """
    try:
        tree = ast.parse(stripped)
    except SyntaxError:
        return []
    excluded: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            excluded.add(id(node.func))
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for child in ast.walk(target):
                    excluded.add(id(child))
    positions: list[tuple[int, int, list[str]]] = []
    names = [n for n in scope_names if n not in ("True", "False", "None")]
    for node in ast.walk(tree):
        if id(node) in excluded:
            continue
        start = getattr(node, "col_offset", None)
        end = getattr(node, "end_col_offset", None)
        if start is None or end is None or not 0 <= start < end <= len(stripped):
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            ingredients = [
                n for n in names[:_MAX_INGREDIENT_NAMES] if n != node.id
            ] + [c for c in constants if c != node.id] + ["''", "0", "None"]
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                ingredients = ["''"] if node.value else []
            elif isinstance(node.value, bool):
                ingredients = []
            elif isinstance(node.value, (int, float)):
                ingredients = ["0"] if node.value else []
            elif node.value is None:
                ingredients = ["''", "0"]
            else:
                ingredients = []
        else:
            continue
        ingredients = [i for i in ingredients if i != stripped[start:end]]
        if ingredients:
            positions.append((start, end, ingredients))
    positions.sort()
    singles: list[tuple[int, int, int, str]] = []
    for pos_rank, (start, end, ingredients) in enumerate(positions):
        for ing_rank, ingredient in enumerate(ingredients):
            singles.append(
                (
                    pos_rank + ing_rank,
                    pos_rank,
                    ing_rank,
                    stripped[:start] + ingredient + stripped[end:],
                )
            )
    rendered: list[str] = []
    seen: set[str] = set()
    for _cost, _pos, _ing, candidate in sorted(singles):
        if candidate != stripped and candidate not in seen:
            seen.add(candidate)
            rendered.append(candidate)
            if len(rendered) >= _MAX_INGREDIENT_EDITS_PER_LINE:
                return rendered
    # Pair form: two positions take the same neutral literal (the
    # diagnosed empty-constants shape), behind every single.
    for first in range(len(positions)):
        for second in range(first + 1, len(positions)):
            s1, e1, ing1 = positions[first]
            s2, e2, ing2 = positions[second]
            if e1 > s2:
                continue
            for neutral in ("''", "0", "None"):
                if neutral not in ing1 or neutral not in ing2:
                    continue
                candidate = (
                    stripped[:s1] + neutral + stripped[e1:s2] + neutral + stripped[e2:]
                )
                if candidate != stripped and candidate not in seen:
                    seen.add(candidate)
                    rendered.append(candidate)
                    if len(rendered) >= _MAX_INGREDIENT_EDITS_PER_LINE:
                        return rendered
    return rendered


def _guard_statement_candidates(
    stripped: str,
    helpers: Sequence[str],
    constants: Sequence[str],
    scope_names: Sequence[str],
) -> list[str]:
    """Guard-statement neighbours of a ``pass`` placeholder line.

    A missing statement is generated from in-scope material only:
    ``if a in b: raise ValueError('')`` / ``not in`` over ordered
    scope-name pairs (collection side may be a module constant),
    ``if a is None`` / ``if not a`` guards, and bare helper calls
    ``helper(a)`` / ``helper()``. Diagonal order by name recency
    ranks, bounded and deterministic; the verifier decides. Only a
    bare ``pass`` line qualifies, so other lines pay no dilution.
    """
    if stripped != "pass":
        return []
    names = [
        n for n in scope_names if n not in ("True", "False", "None")
    ][:_MAX_GUARD_NAMES]
    scored: list[tuple[int, int, str]] = []

    def collection_like(name: str) -> bool:
        # Lexical role prior: ``*_ids``/``*_set``/plural names read as
        # the collection side of a membership guard, singular names as
        # its subject. Ordering only; every pair is still generated.
        return name.endswith(("_ids", "_set", "_list", "_map", "_dict", "s"))

    subjects = sorted(names, key=lambda n: (collection_like(n), names.index(n)))
    collections = sorted(
        names + [c for c in constants if c not in names],
        key=lambda n: (not collection_like(n), (names + list(constants)).index(n)),
    )
    for rank_a, a in enumerate(subjects):
        for rank_b, b in enumerate(collections):
            if a == b:
                continue
            scored.append(
                (rank_a + rank_b, 0, f"if {a} in {b}: raise ValueError('')")
            )
            scored.append(
                (rank_a + rank_b + 1, 1, f"if {a} not in {b}: raise ValueError('')")
            )
        scored.append((rank_a + 2, 2, f"if {a} is None: raise ValueError('')"))
        scored.append((rank_a + 3, 3, f"if not {a}: raise ValueError('')"))
    for rank_h, helper in enumerate(helpers):
        scored.append((rank_h + 2, 4, f"{helper}()"))
        for rank_a, a in enumerate(names):
            if a != helper:
                scored.append((rank_h + rank_a + 1, 4, f"{helper}({a})"))
    rendered: list[str] = []
    seen: set[str] = set()
    for _cost, _kind, candidate in sorted(scored):
        if candidate not in seen:
            seen.add(candidate)
            rendered.append(candidate)
            if len(rendered) >= _MAX_GUARD_EDITS_PER_LINE:
                break
    return rendered


def _except_tuple_candidates(
    stripped: str, exception_names: Sequence[str]
) -> list[str]:
    """Except-clause neighbours adding one exception name.

    ``except (A, B) as e:`` -> ``except (A, B, New) as e:`` and
    ``except A:`` -> ``except (A, New):`` for each pool name not
    already present (oracle-test names first, then builtins).
    Degenerate generic names are never inserted. Only except lines
    qualify; bounded and deterministic.
    """
    match = re.match(r"except\s+(.+?):\s*$", stripped)
    if not match:
        return []
    body = match.group(1)
    as_match = re.match(r"(.+?)\s+as\s+(\w+)$", body)
    suffix = ""
    if as_match:
        body, suffix = as_match.group(1), f" as {as_match.group(2)}"
    if body.startswith("(") and body.endswith(")"):
        present = [part.strip() for part in body[1:-1].split(",") if part.strip()]
    elif re.fullmatch(r"[\w.]+", body):
        present = [body]
    else:
        return []
    rendered: list[str] = []
    for name in exception_names:
        if name in present or name in ("Exception", "BaseException"):
            continue
        rendered.append(
            "except (" + ", ".join(present + [name]) + ")" + suffix + ":"
        )
        if len(rendered) >= _MAX_EXCEPT_EDITS_PER_LINE:
            break
    return rendered


def _helper_condition_candidates(
    stripped: str,
    signatures: Sequence[tuple[str, tuple[str, ...], tuple[str, ...]]],
    scope_names: Sequence[str],
) -> list[str]:
    """Predicate-replacement neighbours of an ``if``/``while`` line.

    The whole condition is replaced by a call to an in-scope helper
    (full-signature filling as in point 14): ``if helper(subject,
    ''):``. A validating helper raises for the bad case and returns
    a falsy ``None`` for the good one, so the guarded raise below
    becomes unreachable -- the two-line-core shape the wrapping forms
    cannot express (they also never parsed ``if`` lines at all).
    Subjects are scope names mentioned in the condition, recency
    order; bounded and deterministic.
    """
    match = re.match(r"(if|while)\s+(.+):\s*$", stripped)
    if not match or not signatures:
        return []
    keyword, condition = match.group(1), match.group(2)
    subjects = [
        name
        for name in scope_names
        if re.search(rf"\b{re.escape(name)}\b", condition)
    ]
    rendered: list[str] = []
    seen: set[str] = set()
    for helper, positional, keywords in signatures:
        for subject in subjects:
            used_subject = False
            parts: list[str] = []
            for param in positional:
                if param in scope_names and param != subject:
                    parts.append(param)
                elif not used_subject:
                    parts.append(subject)
                    used_subject = True
                else:
                    parts.append("''")
            for param in keywords:
                parts.append(
                    f"{param}={param if param in scope_names else chr(39) * 2}"
                )
            candidate = f"{keyword} {helper}({', '.join(parts)}):"
            if candidate != stripped and candidate not in seen:
                seen.add(candidate)
                rendered.append(candidate)
                if len(rendered) >= _MAX_HELPER_EDITS_PER_LINE:
                    return rendered
    return rendered


# One anchored edit: (start, end, replacement, kind) in stripped-line
# coordinates; an insertion has start == end.
_AnchoredEdit = tuple[int, int, str, str]


def _anchored_edits(
    line: str,
    fragments: Sequence[Fragment],
    test_strings: Sequence[str],
    *,
    swaps: bool = True,
) -> list[_AnchoredEdit]:
    """Bounded one-edit neighbours of the original line, as edits.

    Three edit kinds, all keeping every other token of the line verbatim:
    swap a boolean literal or comparison operator for its complement
    (plus the boundary neighbour for ``<``/``>``/``<=``/``>=``, the
    off-by-one edit — the measured ``check=False`` -> ``True`` fix is
    this neighbour, unreachable by mold ranking within budget),
    substitute a string literal with an oracle-assert literal, and insert
    a no-slot donor fragment (attribute call ``.lower()`` or bare
    attribute access ``.name``) after an eligible name (operand,
    comprehension element, call argument — not an attribute name, callee,
    assignment/keyword target or ``for`` target). Slot-bearing fragments
    are left to mold composition, which can instantiate their slots.
    A fragment whose attribute already occurs in the line is skipped
    (additive only, as in composition). Swaps never rewrite inside a
    string literal. Order: swaps in source position order, literal
    substitutions in assert order, then insertions position-major
    (earliest operand first) with fragments in the caller's ranked
    order. Bounded and deterministic; the verifier decides, as for
    every candidate.
    """
    stripped = line.strip()
    edits: list[_AnchoredEdit] = []
    seen: set[tuple[int, int, str]] = set()

    def add(start: int, end: int, replacement: str, kind: str) -> None:
        key = (start, end, replacement)
        if key not in seen:
            seen.add(key)
            edits.append((start, end, replacement, kind))

    if swaps:
        for start, end, replacement in _swap_edits(stripped):
            add(start, end, replacement, "swap")

    for match in _TOKEN.finditer(stripped):
        if match.lastgroup != "string":
            continue
        for value in test_strings[:_MAX_TEST_LITERALS]:
            if value != match.group():
                add(match.start(), match.end(), value, "literal")
    present_attributes = set(re.findall(r"\.([A-Za-z_]\w*)", stripped))
    usable = [
        fragment
        for fragment in fragments
        if fragment.kind in ("attribute_call", "attribute_access")
        and "{" not in fragment.shape
        and fragment.attribute not in present_attributes
    ]
    positions: list[int] = []
    for match in _TOKEN.finditer(stripped):
        if match.lastgroup != "name" or keyword.iskeyword(match.group()):
            continue
        before = stripped[: match.start()].rstrip()
        after = stripped[match.end() :]
        if before.endswith(".") or re.search(r"\bfor$", before):
            continue  # attribute name or for-target: not an operand
        if after.startswith("(") or re.match(r"\s*=(?!=)", after):
            continue  # callee or assignment/keyword target
        positions.append(match.end())
    for position in positions:
        for fragment in usable:
            add(position, position, fragment.shape, "insertion")
            if len(edits) >= _MAX_ANCHORED_PER_LINE:
                return edits[:_MAX_ANCHORED_PER_LINE]
    return edits[:_MAX_ANCHORED_PER_LINE]


def _apply_edits(stripped: str, edits: Sequence[_AnchoredEdit]) -> str:
    rendered = stripped
    # Right to left so earlier coordinates stay valid; at one start, the
    # wider span applies before an insertion at its boundary.
    for start, end, replacement, _kind in sorted(
        edits, key=lambda edit: (edit[0], edit[1]), reverse=True
    ):
        rendered = rendered[:start] + replacement + rendered[end:]
    return rendered


def _anchored_candidates(
    line: str,
    fragments: Sequence[Fragment],
    test_strings: Sequence[str],
    *,
    swaps: bool = True,
) -> list[str]:
    """One-edit neighbours of the original line, values preserved."""
    stripped = line.strip()
    rendered: list[str] = []
    seen: set[str] = set()
    for edit in _anchored_edits(line, fragments, test_strings, swaps=swaps):
        candidate = _apply_edits(stripped, [edit])
        if candidate != stripped and candidate not in seen:
            seen.add(candidate)
            rendered.append(candidate)
    return rendered


def _anchored_pair_candidates(
    line: str,
    fragments: Sequence[Fragment],
    test_strings: Sequence[str],
) -> list[str]:
    """Two coordinated anchored edits on one line, values preserved.

    Pairs of non-overlapping edits from the bounded one-edit list (an
    insertion strictly inside a replaced span, or two insertions at one
    point, would not compose), ordered diagonally by the sum of the two
    edits' ranks in that list so the strongest pairs come first, bounded
    per line. Two assert-literal substitutions are never paired:
    measured, ``replace('Hello World', 'hello-world')`` memorizes the
    oracle's input/output pair instead of repairing, so that combination
    is excluded by construction (two key renames on one line are the
    disclosed cost). This is the measured ``snapshot_name`` shape: an
    assert-literal key substitution plus a ``.name`` insertion, neither
    of which passes alone. The verifier decides, as for every candidate.
    """
    stripped = line.strip()
    edits = _anchored_edits(line, fragments, test_strings, swaps=True)
    pairs = sorted(
        (first + second, first, second)
        for first in range(len(edits))
        for second in range(first + 1, len(edits))
    )
    rendered: list[str] = []
    seen: set[str] = set()
    for _total, first, second in pairs:
        edit_a, edit_b = edits[first], edits[second]
        overlaps = max(edit_a[0], edit_b[0]) < min(edit_a[1], edit_b[1]) or (
            edit_a[0] == edit_a[1] == edit_b[0] == edit_b[1]
        )
        if overlaps or (edit_a[3] == edit_b[3] == "literal"):
            continue
        candidate = _apply_edits(stripped, [edit_a, edit_b])
        if candidate != stripped and candidate not in seen:
            seen.add(candidate)
            rendered.append(candidate)
            if len(rendered) >= _MAX_ANCHORED_PAIRS_PER_LINE:
                break
    return rendered


def _conjunct_deletion_edits(stripped: str) -> list[tuple[int, int, str]]:
    """Segment deletions dropping one ``and``/``or`` operand.

    Unlike _deletion_candidates (which re-renders the whole BoolOp
    parenthesised), these edits delete only the operand-plus-joiner
    segment, so they compose with a second edit inside a remaining
    operand without span overlap.
    """
    attempts = [(stripped, 0)]
    if stripped.endswith(":"):
        attempts.append((stripped + "\n    pass", 0))
    attempts.append((f"({stripped.rstrip(',')})", 1))
    tree: ast.Module | None = None
    offset = 0
    for text, shift in attempts:
        try:
            tree = ast.parse(text)
            offset = shift
            break
        except SyntaxError:
            continue
    if tree is None:
        return []
    edits: list[tuple[int, int, str]] = []
    seen: set[tuple[int, int, str]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.BoolOp) or len(node.values) < 2:
            continue
        spans = [
            (
                (value.col_offset - offset),
                ((value.end_col_offset or value.col_offset) - offset),
            )
            for value in node.values
        ]
        for index, (start, end) in enumerate(spans):
            if index > 0:
                key = (spans[index - 1][1], end, "")
            else:
                key = (start, spans[1][0], "")
            if 0 <= key[0] < key[1] <= len(stripped) and key not in seen:
                seen.add(key)
                edits.append(key)
    return edits


def _cross_pair_candidates(stripped: str, helpers: Sequence[str]) -> list[str]:
    """Deletion + helper-substitution pairs on one line.

    Some fixes need two coordinated edits from different streams: drop
    a legacy bypass conjunct AND replace an inline chain with the
    in-scope helper that encapsulates it (held-out r12 shape; neither
    edit alone passes, and anchored pairs only paired anchored edits).
    Pairs are non-overlapping segment edits, diagonal order by the two
    edits' ranks, bounded per line; the verifier decides.
    """
    if not helpers:
        return []
    deletions = _conjunct_deletion_edits(stripped)
    # True substitutions (the helper encapsulates the replaced chain, so
    # the original text does not survive inside the replacement) are a
    # stronger prior than wraps, which keep the defective chain verbatim.
    helper_edits = sorted(
        _helper_edits(stripped, helpers),
        key=lambda edit: stripped[edit[0] : edit[1]] in edit[2],
    )
    if not deletions or not helper_edits:
        return []
    pairs = sorted(
        (first + second, first, second)
        for first in range(len(deletions))
        for second in range(len(helper_edits))
    )
    rendered: list[str] = []
    seen: set[str] = set()
    for _total, first, second in pairs:
        edit_a, edit_b = deletions[first], helper_edits[second]
        if max(edit_a[0], edit_b[0]) < min(edit_a[1], edit_b[1]):
            continue
        candidate = stripped
        for start, end, replacement in sorted(
            (edit_a, edit_b), key=lambda edit: edit[0], reverse=True
        ):
            candidate = candidate[:start] + replacement + candidate[end:]
        if candidate != stripped and candidate not in seen:
            seen.add(candidate)
            rendered.append(candidate)
            if len(rendered) >= _MAX_ANCHORED_PAIRS_PER_LINE:
                break
    return rendered


def _assert_literals(test_source: str) -> tuple[list[str], list[str]]:
    """String/number literals inside the oracle tests' ``assert`` statements.

    Assertions state the expected behaviour, so their literals are the
    strongest specification signal available in the known test-oracle
    setting (a repair may need a literal that exists nowhere in the
    target or corpus, e.g. an expected dict key). Literals elsewhere in
    the test module (fixtures, fakes) are not recalled. Source order,
    deduplicated, bounded by the caller.
    """
    strings: list[str] = []
    numbers: list[str] = []
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return strings, numbers
    constants: list[ast.Constant] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            constants.extend(
                child
                for child in ast.walk(node)
                if isinstance(child, ast.Constant)
            )
    for node in sorted(constants, key=lambda n: (n.lineno, n.col_offset)):
        if isinstance(node.value, str) and repr(node.value) not in strings:
            strings.append(repr(node.value))
        elif (
            isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
            and repr(node.value) not in numbers
        ):
            numbers.append(repr(node.value))
    return strings, numbers


def _recall_values(
    target: str,
    corpus: Sequence[str],
    test_source: str = "",
    corpus_counters: tuple[Counter[str], Counter[str]] | None = None,
) -> dict[str, list[str]]:
    """Slot values prioritised by target scope, then corpus frequency.

    Names and literals come from the AST, so docstring words never pollute
    the recall pools. Order is the priority: target parameters and in-scope
    names in source order (defined function/class names last), the target's
    own literals, a bounded beyond-cap reserve for the oracle asserts'
    literals (expressible, without displacing the measured head), then
    corpus literals by descending frequency (shorter, then lexicographic,
    as deterministic tie-breaks).
    """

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

    target_strings, target_numbers = _source_literals(target)
    if corpus_counters is None:
        corpus_strings, corpus_numbers = _corpus_literal_counters(corpus)
    else:
        # Frozen counters from a prepared corpus: copy so pool
        # ranking can never mutate the preparation.
        corpus_strings = Counter(dict(corpus_counters[0]))
        corpus_numbers = Counter(dict(corpus_counters[1]))

    def pool(
        own: list[str],
        frequent: Counter[str],
        *,
        reserve_single_char: bool = False,
        test_values: list[str] | None = None,
    ) -> list[str]:
        ranked = sorted(frequent, key=lambda v: (-frequent[v], len(v), v))
        # Oracle-assert literals get a bounded reserve appended beyond
        # the pool cap: guaranteed expressible in mold instantiations
        # even when the target's own literals fill the pool (the
        # measured snapshot_name failure), without displacing anything
        # already measured -- interleaving them at the head pushed the
        # separator '-' down the slug pool (+28 candidates on the
        # type-demotion fixture) and reserving the tail displaced '-'
        # entirely (slug real-corpus 63 -> budget_exhausted). Early
        # access to a test literal is the anchored substitution's job,
        # not the pool's; the pool only guarantees expressibility.
        test_reserve = [
            value
            for value in ordered_unique(test_values or [])
            if value not in own
        ][:_MAX_TEST_LITERALS]

        def with_reserve(selected: list[str]) -> list[str]:
            selected = ordered_unique(selected)[:_MAX_VALUES_PER_TYPE]
            return selected + [
                value for value in test_reserve if value not in selected
            ]

        if not reserve_single_char:
            return with_reserve(own + ranked)
        # Stratified string recall: target literals, frequent literals up
        # to half the pool, then frequent single-character literals
        # (generic separators such as '-' or ':' transfer across modules,
        # while frequent long literals are usually domain-specific), then
        # the remaining frequent literals. Same bounded pool size.
        selected = ordered_unique(own)
        for value in ranked:
            if len(selected) >= _MAX_VALUES_PER_TYPE // 2:
                break
            if value not in selected:
                selected.append(value)

        def is_single_char(value: str) -> bool:
            try:
                literal = ast.literal_eval(value)
            except (SyntaxError, ValueError):
                return False
            return isinstance(literal, str) and len(literal) == 1

        for value in ranked:
            if len(selected) >= _MAX_VALUES_PER_TYPE:
                break
            if value not in selected and is_single_char(value):
                selected.append(value)
        for value in ranked:
            if len(selected) >= _MAX_VALUES_PER_TYPE:
                break
            if value not in selected:
                selected.append(value)
        return with_reserve(selected)

    test_strings, test_numbers = _assert_literals(test_source)
    return {
        "name": names[:_MAX_VALUES_PER_TYPE],
        "string": pool(
            ordered_unique(target_strings),
            corpus_strings,
            reserve_single_char=True,
            test_values=test_strings,
        ),
        "number": pool(
            ordered_unique(target_numbers),
            corpus_numbers,
            test_values=test_numbers,
        ),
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
            if part in _SLOT_PARTS:
                out.append(combo[slot_index])
                slot_index += 1
            else:
                out.append(part)
        rendered.append("".join(out))
    return rendered


class _LazyInstantiations:
    """_instantiations on demand: same order, computed per index.

    Streams used to materialise up to _MAX_COMBOS_PER_MOLD rendered
    lines per mold before any oracle ran, although the budget
    consumes few combos per stream. Index decomposition is
    mixed-radix over the slot pools (last pool fastest), exactly
    itertools.product order; computed indices are cached because
    push() and generate_entries() both read the head combo.
    """

    def __init__(
        self, mold: Mold, values: dict[str, list[str]],
        limit: int = _MAX_COMBOS_PER_MOLD,
    ) -> None:
        self._mold = mold
        self._pools = [values.get(slot, []) for slot in mold.slot_types]
        if any(not pool for pool in self._pools):
            self._length = 0
        else:
            total = 1
            for pool in self._pools:
                total *= len(pool)
            self._length = min(limit, total)
        self._cache: dict[int, str] = {}

    def __len__(self) -> int:
        return self._length

    def __getitem__(self, index: int) -> str:
        if not 0 <= index < self._length:
            raise IndexError(index)
        cached = self._cache.get(index)
        if cached is not None:
            return cached
        combo: list[str] = [""] * len(self._pools)
        remainder = index
        for position in range(len(self._pools) - 1, -1, -1):
            pool = self._pools[position]
            combo[position] = pool[remainder % len(pool)]
            remainder //= len(pool)
        out: list[str] = []
        slot_index = 0
        for part in self._mold.parts:
            if part in _SLOT_PARTS:
                out.append(combo[slot_index])
                slot_index += 1
            else:
                out.append(part)
        rendered = "".join(out)
        self._cache[index] = rendered
        return rendered

    def __iter__(self):
        return (self[index] for index in range(self._length))


def _mold_tokens(mold: Mold) -> list[tuple[str, str]]:
    return list(mold.typed_tokens)


def _structural_distance(mold: Mold, target_tokens: Sequence[tuple[str, str]]) -> int:
    """Token edit distance between a mold's shape and the target line.

    A slot matches a target token of the same type for free; literal tokens
    must match exactly. This ranks a same-shape mold (``return {name} +
    {name}`` for ``return a - b``: one operator substitution) above molds
    that merely share frequent literal tokens but have a different
    structure — the measured real-corpus ranking failure.

    Bit-parallel Myers/Hyyro Levenshtein over the mold's cached
    masks: identical distances to the cell-by-cell DP it replaced
    (exhaustive gate research/slotfill/
    structural_distance_bitparallel_e2e.py), O(|target|) bigint
    steps per pair instead of O(|mold| * |target|) cells.
    """
    literal_masks, slot_masks, all_bits, top_bit, score = \
        mold._distance_masks
    if score == 0:
        return len(target_tokens)
    literal_get = literal_masks.get
    slot_get = slot_masks.get
    positive = all_bits
    negative = 0
    for target_kind, target_text in target_tokens:
        equal = literal_get(target_text, 0) | slot_get(target_kind, 0)
        x_vertical = equal | negative
        x_horizontal = (((equal & positive) + positive) ^ positive) | equal
        positive_horizontal = negative | ~(x_horizontal | positive)
        negative_horizontal = positive & x_horizontal
        if positive_horizontal & top_bit:
            score += 1
        if negative_horizontal & top_bit:
            score -= 1
        positive_horizontal = ((positive_horizontal << 1) | 1) & all_bits
        negative_horizontal = (negative_horizontal << 1) & all_bits
        positive = (negative_horizontal
                    | ~(x_vertical | positive_horizontal)) & all_bits
        negative = positive_horizontal & x_vertical
    return score


# Methods whose result is a builtin str/bytes value regardless of the
# receiver's exact class in ordinary code (str.strip, bytes.strip, ...).
_TEXT_RETURNING_METHODS = frozenset(
    {
        "capitalize",
        "casefold",
        "center",
        "decode",
        "encode",
        "expandtabs",
        "format",
        "format_map",
        "join",
        "ljust",
        "lower",
        "lstrip",
        "removeprefix",
        "removesuffix",
        "replace",
        "rjust",
        "rstrip",
        "strip",
        "swapcase",
        "title",
        "upper",
        "zfill",
    }
)
_TEXT_ATTRIBUTES = frozenset(
    name for name in dir(str) + dir(bytes) if not name.startswith("_")
)
# Operators a builtin str/bytes value does not support at all. ``%`` is
# excluded (printf-style formatting) and ``+``/``*`` are handled by operand.
_TEXT_UNSUPPORTED_OPS = (
    ast.Sub,
    ast.Div,
    ast.FloorDiv,
    ast.MatMult,
    ast.BitOr,
    ast.BitAnd,
    ast.BitXor,
    ast.LShift,
    ast.RShift,
    ast.Pow,
)


def _known_text_result(node: ast.expr) -> bool:
    """True when the expression is statically a builtin str/bytes value."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (str, bytes))
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        return node.func.attr in _TEXT_RETURNING_METHODS
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _known_text_result(node.left) and _known_text_result(node.right)
    return False


def _is_number_literal(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, (int, float))


def _is_float_literal(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, float)


@functools.lru_cache(maxsize=4096)
def _degenerate(rendered: str) -> bool:
    """True for overbroad/degenerate except clauses.

    An except tuple with duplicate entries, or mixing bare
    ``Exception``/``BaseException`` with specific types (or standing
    alone), swallows far more than a precise repair: the held-out r9
    proposal ``except (Exception, Exception, ...)`` passed its oracle
    while widening the handler. Demoted behind precise candidates,
    never excluded (declared calibration on that diagnosis).
    """
    try:
        # An except line alone does not parse; wrap it in a skeleton.
        tree = ast.parse("try:\n    pass\n" + rendered.strip() + "\n    pass")
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is not None:
            names = [
                elt.id
                for elt in ast.walk(node.type)
                if isinstance(elt, ast.Name)
            ]
            if len(names) != len(set(names)):
                return True
            if any(n in ("Exception", "BaseException") for n in names):
                return True
    return False


@functools.lru_cache(maxsize=8192)
def _type_implausible(rendered: str) -> bool:
    """True when a candidate line cannot type-check for builtin str/bytes.

    Narrow on purpose: only operations on a statically known text result
    (a literal or a ``strip``/``lower``/``replace``-style chain) count —
    an attribute str/bytes does not have (``.strip().isoformat()``), an
    unsupported operator (``chain / 'x'``, ``chain - name``), text plus a
    number, or text times text/float. Unknown-typed expressions are never
    flagged. Callers demote such candidates; they never exclude them.

    Cached like ``_degenerate`` (pure str->bool; rendered repeats across
    streams/lines/instances) with a substring prefilter: no quote means
    no str/bytes literal or f-string, so without a text-returning method
    name there is no statically known text result and the verdict is
    False without parsing. Prefilter false positives only fall through
    to the parse (gate: research/slotfill/type_implausible_cache_e2e.py).
    """
    if "'" not in rendered and '"' not in rendered and not any(
        name in rendered for name in _TEXT_RETURNING_METHODS
    ):
        return False
    try:
        tree = ast.parse(rendered.strip())
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if _known_text_result(node.value) and node.attr not in _TEXT_ATTRIBUTES:
                return True
        elif isinstance(node, ast.BinOp):
            left_text = _known_text_result(node.left)
            right_text = _known_text_result(node.right)
            if (left_text or right_text) and isinstance(
                node.op, _TEXT_UNSUPPORTED_OPS
            ):
                return True
            if isinstance(node.op, ast.Add) and (
                (left_text and _is_number_literal(node.right))
                or (right_text and _is_number_literal(node.left))
            ):
                return True
            if isinstance(node.op, ast.Mult) and (
                (left_text and right_text)
                or (left_text and _is_float_literal(node.right))
                or (right_text and _is_float_literal(node.left))
            ):
                return True
        elif (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.op, (ast.USub, ast.UAdd, ast.Invert))
            and _known_text_result(node.operand)
        ):
            return True
    return False


_CASE_METHODS = frozenset({"lower", "upper", "casefold"})
_STRIP_METHODS = frozenset({"strip", "lstrip", "rstrip"})


def _is_no_arg_call(node: ast.expr, methods: frozenset[str]) -> str | None:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in methods
        and not node.args
        and not node.keywords
    ):
        return node.func.attr
    return None


class _Canonicaliser(ast.NodeTransformer):
    """Semantics-preserving rewrites for builtin str/number values.

    Only rewrites that cannot change the value of a builtin str/bytes or
    number expression: identity ``replace(x, x)`` on a known text chain,
    duplicate idempotent no-arg ``strip``/case calls, no-arg strip/case
    commutation (whitespace is case-invariant), moving a case call inward
    across ``replace`` whose literals are already case-invariant, ``* 1``,
    and ``+ ''`` on a known text value. ``+ 0`` is deliberately absent: it
    raises for str, so it is not equivalent to the bare expression.
    """

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if not isinstance(node.func, ast.Attribute):
            return node
        attr = node.func.attr
        receiver = node.func.value
        if (
            attr == "replace"
            and len(node.args) == 2
            and not node.keywords
            and _known_text_result(receiver)
            and all(
                isinstance(arg, ast.Constant) for arg in node.args
            )
            and node.args[0].value == node.args[1].value  # type: ignore[attr-defined]
        ):
            return receiver
        if _is_no_arg_call(node, _CASE_METHODS | _STRIP_METHODS) and (
            _is_no_arg_call(receiver, frozenset({attr})) is not None
        ):
            return receiver  # duplicate idempotent call: strip().strip()
        if _is_no_arg_call(node, _STRIP_METHODS) and (
            case := _is_no_arg_call(receiver, _CASE_METHODS)
        ):
            # strip(lower(x)) == lower(strip(x)); case call outermost.
            inner = ast.Call(
                func=ast.Attribute(value=receiver.func.value, attr=attr, ctx=ast.Load()),  # type: ignore[attr-defined]
                args=[],
                keywords=[],
            )
            return ast.Call(
                func=ast.Attribute(value=inner, attr=case, ctx=ast.Load()),
                args=[],
                keywords=[],
            )
        if (
            _is_no_arg_call(node, _CASE_METHODS)
            and isinstance(receiver, ast.Call)
            and isinstance(receiver.func, ast.Attribute)
            and receiver.func.attr == "replace"
            and len(receiver.args) == 2
            and not receiver.keywords
            and all(
                isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                for arg in receiver.args
            )
        ):
            fold = {"lower": str.lower, "upper": str.upper, "casefold": str.casefold}[
                attr
            ]
            literals = [arg.value for arg in receiver.args]  # type: ignore[attr-defined]
            if all(fold(literal) == literal for literal in literals):
                # replace(a, b).lower() == replace(lower(...), a, b) when
                # neither literal changes under the case fold.
                inner = ast.Call(
                    func=ast.Attribute(
                        value=receiver.func.value, attr=attr, ctx=ast.Load()
                    ),
                    args=[],
                    keywords=[],
                )
                return ast.Call(
                    func=ast.Attribute(value=inner, attr="replace", ctx=ast.Load()),
                    args=receiver.args,
                    keywords=[],
                )
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        self.generic_visit(node)
        left, right = node.left, node.right

        def is_constant(expr: ast.expr, value: object) -> bool:
            return isinstance(expr, ast.Constant) and expr.value == value

        if isinstance(node.op, ast.Mult):
            if is_constant(right, 1):
                return left
            if is_constant(left, 1):
                return right
        if isinstance(node.op, ast.Add):
            if is_constant(right, "") and _known_text_result(left):
                return left
            if is_constant(left, "") and _known_text_result(right):
                return right
        return node


@functools.lru_cache(maxsize=4096)
def _canonical_line_key(rendered: str) -> str:
    """Equivalence key for a candidate line (see ``_Canonicaliser``).

    Unparseable fragments key on their raw text, so they keep flowing to
    the existing invalid-candidate accounting instead of being merged.
    """
    try:
        tree = ast.parse(rendered.strip())
    except SyntaxError:
        return "raw:" + rendered.strip()
    previous = ""
    for _ in range(8):  # rewrites move case calls one step per pass
        tree = _Canonicaliser().visit(tree)
        ast.fix_missing_locations(tree)
        key = ast.dump(tree)
        if key == previous:
            break
        previous = key
    return previous


def _kind_round_robin(pool: list[dict[str, Any]],
                      key: str | tuple[str, ...] = "kind"
                      ) -> list[dict[str, Any]]:
    """Reorder a generated pool round-robin by candidate ``kind``.

    Kinds cycle in first-appearance order, within-kind order preserved;
    type-implausible entries stay behind every plausible one (mirrors
    the heap tier). Pure permutation: same entries, no oracle calls.
    ``key`` may be a tuple of entry fields for joint buckets, e.g.
    ``("kind", "line_index")`` so one line cannot flood a kind.
    """
    out: list[dict[str, Any]] = []
    for implausible in (0, 1):
        groups: dict[Any, list[dict[str, Any]]] = {}
        for entry in pool:
            if entry["implausible"] == implausible:
                bucket = (tuple(entry[field] for field in key)
                          if isinstance(key, tuple) else entry[key])
                groups.setdefault(bucket, []).append(entry)
        queues = list(groups.values())
        while queues:
            queues = [q for q in queues if q]
            for queue in queues:
                out.append(queue.pop(0))
    return out

def _kind_cap_tail(tail: list[dict[str, Any]], cap: int = 8
                   ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split a kind-RR tail into capped head and deferred overflow.

    At most ``cap`` plausible entries per ``kind`` stay; overflow and
    every type-implausible entry defer (relative order preserved in
    both lists), so fresh continuation candidates can fill the budget
    instead of the 9th+ entry of a flooding kind. Pure partition.
    """
    capped: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for entry in tail:
        if not entry["implausible"] and counts[entry["kind"]] < cap:
            counts[entry["kind"]] += 1
            capped.append(entry)
        else:
            deferred.append(entry)
    return capped, deferred


def _feedback_similarity(entry: dict[str, Any],
                         probe: dict[str, Any]) -> float:
    """Token Jaccard to a probe entry + same-line/kind bonuses."""
    a = {v for _, v in _typed_tokens(entry["rendered"])}
    b = {v for _, v in _typed_tokens(probe["rendered"])}
    sim = len(a & b) / max(1, len(a | b))
    if entry["line_index"] == probe["line_index"]:
        sim += 0.25
    if entry["kind"] == probe["kind"]:
        sim += 0.10
    return sim


def _feedback_rerank(remaining: list[dict[str, Any]],
                     probe_results: list[tuple[dict[str, Any], int, tuple]]
                     ) -> tuple[list[dict[str, Any]], int, int]:
    """Reorder the untried pool by similarity to the best partial
    probe candidate (most tests passed, earliest on ties). Returns
    (reordered, best_tests_passed, positions_changed). Pure reorder
    of ``remaining``; implausible tier stays last."""
    if not probe_results or not remaining:
        return list(remaining), 0, 0
    best_entry, best_passed, _names = max(
        probe_results, key=lambda r: r[1])
    order = sorted(
        enumerate(remaining),
        key=lambda pair: (pair[1]["implausible"],
                          -_feedback_similarity(pair[1], best_entry),
                          pair[0]))
    reordered = [entry for _i, entry in order]
    changed = sum(1 for i, entry in enumerate(reordered)
                  if entry is not remaining[i])
    return reordered, best_passed, changed


def _exception_tier(exceptions: tuple) -> int:
    """2=all failures AssertionError, 1=mixed, 0=no assertion signal."""
    if exceptions and all(name == "AssertionError"
                          for name in exceptions):
        return 2
    if "AssertionError" in exceptions:
        return 1
    return 0


def _exception_feedback_rerank(
        remaining: list[dict[str, Any]],
        probe_results: list[tuple[dict[str, Any], tuple]]
) -> tuple[list[dict[str, Any]], int, int, int]:
    """Reorder untried pool by similarity to the best exception-tier
    probe candidate (see ``_exception_tier``; test counts/names are
    not used). Tier 0 everywhere means no signal: order is returned
    unchanged rather than reordering around an arbitrary probe.
    Returns (reordered, best_tier, tier2_probes, positions_changed).
    Pure reorder; implausible tier stays last."""
    tiers = [_exception_tier(exc) for _entry, exc in probe_results]
    best_tier = max(tiers, default=0)
    assert_probes = sum(1 for tier in tiers if tier == 2)
    if not remaining or best_tier == 0:
        return list(remaining), best_tier, assert_probes, 0
    best_entry = probe_results[tiers.index(best_tier)][0]
    order = sorted(
        enumerate(remaining),
        key=lambda pair: (pair[1]["implausible"],
                          -_feedback_similarity(pair[1], best_entry),
                          pair[0]))
    reordered = [entry for _i, entry in order]
    changed = sum(1 for i, entry in enumerate(reordered)
                  if entry is not remaining[i])
    return reordered, best_tier, assert_probes, changed


_CRASH_DEMOTE_SIMILARITY = 0.80


def _crash_demote_rerank(
        remaining: list[dict[str, Any]],
        probe_results: list[tuple[dict[str, Any], tuple]]
) -> tuple[list[dict[str, Any]], int, int]:
    """Demote-only: protect preset order, never promote by similarity.

    Crash-only probes (exception tier 0 with at least one exception:
    no AssertionError, the candidate did not even run cleanly) mark
    their near-duplicates in the untried pool: entries with
    ``_feedback_similarity`` >= 0.80 to any crash probe move to the
    end of their plausibility tier. Both groups keep exact preset
    relative order; assert/mixed probes promote nobody (promoting
    assert-similar entries buried the correct candidate held-out).
    No crash probe means no reorder. Returns
    (reordered, crash_probes, demoted). Pure permutation."""
    crash = [entry for entry, exc in probe_results
             if exc and _exception_tier(exc) == 0]
    if not remaining or not crash:
        return list(remaining), len(crash), 0
    demoted_ids = {
        id(entry) for entry in remaining
        if any(_feedback_similarity(entry, probe)
               >= _CRASH_DEMOTE_SIMILARITY for probe in crash)}
    if not demoted_ids:
        return list(remaining), len(crash), 0
    out: list[dict[str, Any]] = []
    for implausible in (0, 1):
        tier = [e for e in remaining if e["implausible"] == implausible]
        out.extend(e for e in tier if id(e) not in demoted_ids)
        out.extend(e for e in tier if id(e) in demoted_ids)
    return out, len(crash), len(demoted_ids)


def _token_edit_distance(a: str, b: str) -> int:
    """Levenshtein distance over token values of two lines."""
    ta = [v for _, v in _typed_tokens(a)]
    tb = [v for _, v in _typed_tokens(b)]
    prev = list(range(len(tb) + 1))
    for i, x in enumerate(ta, 1):
        cur = [i]
        for j, y in enumerate(tb, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def _min_edit_rerank(pool: list[dict[str, Any]],
                     lines: Sequence[str]) -> list[dict[str, Any]]:
    """Reorder a generated pool by token edit distance vs the original
    line (smallest first, default order breaks ties; type-implausible
    entries stay behind every plausible one, mirroring the heap tier).
    Pure permutation: same entries, no oracle calls."""
    return [entry for _, entry in sorted(
        enumerate(pool),
        key=lambda pair: (pair[1]["implausible"],
                          _token_edit_distance(
                              lines[pair[1]["line_index"]].strip(),
                              pair[1]["rendered"]),
                          pair[0]))]


def _diversity_rerank(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reorder a generated pool by greedy max-min token-set diversity.

    Seed is the first entry of each plausibility tier (default order);
    each next pick maximises the minimum Jaccard distance of its token
    set to the already-picked sets, default order breaking ties.
    Type-implausible entries stay behind every plausible one. Pure
    permutation: same entries, no oracle calls.
    """
    out: list[dict[str, Any]] = []
    for implausible in (0, 1):
        tier = [e for e in pool if e["implausible"] == implausible]
        token_sets = [{v for _, v in _typed_tokens(e["rendered"])}
                      for e in tier]
        picked: list[int] = []
        remaining = list(range(len(tier)))
        while remaining:
            if not picked:
                best = remaining[0]
            else:
                def min_dist(i: int) -> float:
                    return min(
                        1.0 - len(token_sets[i] & token_sets[j])
                        / max(1, len(token_sets[i] | token_sets[j]))
                        for j in picked)
                best = max(remaining, key=lambda i: (min_dist(i), -i))
            picked.append(best)
            remaining.remove(best)
        out.extend(tier[i] for i in picked)
    return out


def _always_evaluated(node: ast.AST):
    """Yield nodes evaluated whenever the statement itself executes.

    Short-circuit/conditional positions are not descended into (BoolOp
    tail, IfExp branches, comprehension element, loop/if bodies, lambda
    and function bodies, annotations, chained-compare tail, assert
    message): a provable failure there might never trigger, so static
    elimination must not claim it.
    """
    yield node
    if isinstance(node, ast.IfExp):
        yield from _always_evaluated(node.test)
    elif isinstance(node, ast.BoolOp):
        yield from _always_evaluated(node.values[0])
    elif isinstance(node, ast.Compare):
        yield from _always_evaluated(node.left)
        yield from _always_evaluated(node.comparators[0])
    elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp,
                           ast.GeneratorExp)):
        yield from _always_evaluated(node.generators[0].iter)
    elif isinstance(node, ast.Lambda):
        for default in node.args.defaults:
            yield from _always_evaluated(default)
        for default in node.args.kw_defaults:
            if default is not None:
                yield from _always_evaluated(default)
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for decorator in node.decorator_list:
            yield from _always_evaluated(decorator)
        for default in node.args.defaults:
            yield from _always_evaluated(default)
        for default in node.args.kw_defaults:
            if default is not None:
                yield from _always_evaluated(default)
    elif isinstance(node, ast.ClassDef):
        for decorator in node.decorator_list:
            yield from _always_evaluated(decorator)
        for base in node.bases:
            yield from _always_evaluated(base)
        for keyword_node in node.keywords:
            yield from _always_evaluated(keyword_node.value)
        for stmt in node.body:
            yield from _always_evaluated(stmt)
    elif isinstance(node, ast.AnnAssign):
        yield from _always_evaluated(node.target)
        if node.value is not None:
            yield from _always_evaluated(node.value)
    elif isinstance(node, (ast.If, ast.While)):
        yield from _always_evaluated(node.test)
    elif isinstance(node, (ast.For, ast.AsyncFor)):
        yield from _always_evaluated(node.iter)
        yield from _always_evaluated(node.target)
    elif isinstance(node, ast.Assert):
        yield from _always_evaluated(node.test)
    elif isinstance(node, ast.Match):
        yield from _always_evaluated(node.subject)
    else:
        for child in ast.iter_child_nodes(node):
            yield from _always_evaluated(child)


_DYNAMIC_NAMES = frozenset(
    {"exec", "eval", "globals", "locals", "vars", "__import__"})


def _static_filter_context(
    source: str, test_source: str
) -> tuple[frozenset[str], frozenset[int]] | None:
    """(bound names, try-body line indexes) or None when elimination is
    unsafe: tests expecting an exception, star imports, module
    ``__getattr__``, or dynamic name machinery in the target. Bound
    names over-approximate (any binding anywhere in the module, plus
    builtins), so only a name bound nowhere is ever flagged. Lines
    physically inside a ``try`` body are excluded by the caller; an
    exception caught by a *caller* is a declared limit, not proven.
    """
    if "raises" in test_source or "assertRaises" in test_source:
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    bound = set(dir(builtins)) | {
        "__name__", "__file__", "__doc__", "__package__", "__loader__",
        "__spec__", "__builtins__", "__cached__", "__annotations__"}
    try_lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(
                alias.name == "*" for alias in node.names):
            return None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "__getattr__":
                return None
            bound.add(node.name)
        elif isinstance(node, ast.ClassDef):
            bound.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bound.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                bound.add(alias.asname or alias.name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound.update(node.names)
        elif isinstance(node, (ast.Try, ast.TryStar)):
            for stmt in node.body:
                try_lines.update(range(stmt.lineno - 1, stmt.end_lineno))
        name = getattr(node, "name", None)
        if type(node).__name__ in ("MatchAs", "MatchStar") and name:
            bound.add(name)
        rest = getattr(node, "rest", None)
        if type(node).__name__ == "MatchMapping" and rest:
            bound.add(rest)
        if (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                and node.id in _DYNAMIC_NAMES):
            return None
    return frozenset(bound), frozenset(try_lines)


def _undefined_name_candidate(rendered: str, bound: frozenset[str]) -> bool:
    """True when an always-evaluated Load name is bound nowhere.

    Executing the line then raises NameError; not executing it leaves
    baseline behaviour, which already fails the oracle. Names bound by
    the rendered line itself (assignment/walrus/params) are exempt --
    conservative, since ``x = x + 1`` with x otherwise unbound is
    missed, never falsely skipped.
    """
    try:
        tree = ast.parse(rendered.strip())
    except SyntaxError:
        return False
    local = set(bound)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            local.add(node.id)
        elif isinstance(node, ast.arg):
            local.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                               ast.ClassDef)):
            local.add(node.name)
    return any(
        isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
        and node.id not in local
        for node in _always_evaluated(tree))


# Conservative builtin positional-arity table (min, max; None = unbounded).
# Only applied with no keywords and when the name is shadowed nowhere in
# the target; anything outside the table is never flagged.
_BUILTIN_ARITY = {
    "len": (1, 1), "abs": (1, 1), "bool": (0, 1), "list": (0, 1),
    "set": (0, 1), "tuple": (0, 1), "frozenset": (0, 1), "dict": (0, 1),
    "str": (0, 3), "bytes": (0, 3), "bytearray": (0, 3), "int": (0, 2),
    "float": (0, 1), "complex": (0, 2), "sorted": (1, 1), "sum": (1, 2),
    "min": (1, None), "max": (1, None), "range": (1, 3),
    "enumerate": (1, 2), "isinstance": (2, 2), "issubclass": (2, 2),
    "hasattr": (2, 2), "getattr": (2, 3), "setattr": (3, 3),
    "delattr": (2, 2), "repr": (1, 1), "id": (1, 1), "hash": (1, 1),
    "callable": (1, 1), "dir": (0, 1), "vars": (0, 1), "iter": (1, 2),
    "next": (1, 2), "reversed": (1, 1), "round": (1, 2),
    "divmod": (2, 2), "pow": (2, 3), "format": (1, 2), "chr": (1, 1),
    "ord": (1, 1), "hex": (1, 1), "oct": (1, 1), "bin": (1, 1),
    "input": (0, 1), "type": (1, 3), "object": (0, 0), "slice": (1, 3),
    "memoryview": (1, 1), "ascii": (1, 1), "compile": (3, 6),
}


def _arity_context(source: str, test_source: str):
    """(local signatures, shadowed names, try-body lines) or None.

    Same safety guards as ``_static_filter_context``. A module-level
    function enters the signature table only undecorated, defined
    once, and rebound/shadowed nowhere (any store/arg/import/class of
    the same name anywhere removes it -- over-conservative on purpose).
    """
    if "raises" in test_source or "assertRaises" in test_source:
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    shadowed: set[str] = set()
    try_lines: set[int] = set()
    defs: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(
                alias.name == "*" for alias in node.names):
            return None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "__getattr__":
                return None
            shadowed.add(node.name)
        elif isinstance(node, ast.ClassDef):
            shadowed.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            shadowed.add(node.id)
        elif isinstance(node, ast.arg):
            shadowed.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                shadowed.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            shadowed.add(node.name)
        elif isinstance(node, (ast.Try, ast.TryStar)):
            for stmt in node.body:
                try_lines.update(range(stmt.lineno - 1, stmt.end_lineno))
        if (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                and node.id in _DYNAMIC_NAMES):
            return None
    seen_defs: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name in seen_defs or stmt.decorator_list:
                defs.pop(stmt.name, None)
            else:
                defs[stmt.name] = stmt
            seen_defs.add(stmt.name)
    signatures = {}
    for name, stmt in defs.items():
        rebound = any(
            (isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
             and n.id == name)
            or (isinstance(n, ast.arg) and n.arg == name)
            or (isinstance(n, ast.ClassDef) and n.name == name)
            for n in ast.walk(tree))
        if rebound:
            continue
        args = stmt.args
        pos = [a.arg for a in args.posonlyargs + args.args]
        required = pos[:len(pos) - len(args.defaults)]
        kwonly = [a.arg for a in args.kwonlyargs]
        kw_required = [a.arg for a, d in zip(args.kwonlyargs, args.kw_defaults)
                       if d is None]
        signatures[name] = (pos, required, kwonly, kw_required,
                            args.vararg is not None, args.kwarg is not None)
    return signatures, frozenset(shadowed), frozenset(try_lines)


def _arity_candidate(rendered: str, context) -> bool:
    """True when an always-evaluated call has impossible arity.

    Local signature: too many positionals (no ``*args``), a keyword
    duplicating a positional, an unknown keyword (no ``**kwargs``),
    or a required parameter left unfilled. Builtin table: positional
    count outside the conservative range, no keywords, unshadowed.
    Starred/``**`` calls and names bound by the rendered line itself
    are never flagged.
    """
    signatures, shadowed, _try_lines = context
    try:
        tree = ast.parse(rendered.strip())
    except SyntaxError:
        return False
    local_bound = {
        node.id for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
    local_bound.update(
        node.arg for node in ast.walk(tree) if isinstance(node, ast.arg))
    for node in _always_evaluated(tree):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)):
            continue
        if any(isinstance(a, ast.Starred) for a in node.args):
            continue
        if any(k.arg is None for k in node.keywords):
            continue
        name = node.func.id
        if name in local_bound:
            continue
        npos = len(node.args)
        kws = [k.arg for k in node.keywords]
        if name in signatures:
            pos, required, kwonly, kw_required, vararg, kwarg = (
                signatures[name])
            filled = set(pos[:npos])
            if npos > len(pos) and not vararg:
                return True
            if any(kw in filled for kw in kws):
                return True
            if any(kw not in pos + kwonly for kw in kws) and not kwarg:
                return True
            if set(required) - filled - set(kws):
                return True
            if set(kw_required) - set(kws):
                return True
        elif name in _BUILTIN_ARITY and name not in shadowed and not kws:
            low, high = _BUILTIN_ARITY[name]
            if npos < low or (high is not None and npos > high):
                return True
    return False



@dataclass(frozen=True)
class SlotfillOptions:
    """Consolidated propose_slotfill_repair options (confirm excluded).

    Fields/defaults mirror the propose signature (anti-drift test);
    ``confirm`` stays an explicit argument so executing oracle tests
    is never bundled into a stored options object. Pass as
    ``options=`` instead of loose kwargs; combining with any
    non-default explicit kwarg raises ValueError (fail-closed).
    """

    timeout_seconds: int = 30
    max_candidates: int = 300
    experimental_score_band_rerank: bool = False
    rerank_pool_size: int = 100
    rerank_depth_cap: int = 0
    rerank_head_cap: int = 0
    experimental_operator_negation: bool = False
    experimental_arithmetic: bool = False
    experimental_transposition: bool = False
    experimental_off_by_one: bool = False
    experimental_off_by_one_late_slot: bool = False
    experimental_not_toggle_late_slot: bool = False
    experimental_antonym_late_slot: bool = False
    experimental_sign_toggle_late_slot: bool = False
    experimental_index_toggle_late_slot: bool = False
    experimental_sorted_toggle_late_slot: bool = False
    experimental_ternary_swap_late_slot: bool = False
    experimental_len_toggle_late_slot: bool = False
    experimental_abs_toggle_late_slot: bool = False
    experimental_round_toggle_late_slot: bool = False
    experimental_strip_toggle_late_slot: bool = False
    experimental_kind_round_robin: bool = False
    experimental_min_edit_rerank: bool = False
    experimental_line_round_robin: bool = False
    experimental_kind_rr_head10: bool = False
    experimental_kind_line_rr_head10: bool = False
    experimental_kind_cap_head10: bool = False
    experimental_oracle_feedback_rerank: bool = False
    experimental_exception_feedback_rerank: bool = False
    experimental_crash_demote_rerank: bool = False
    experimental_diversity_rerank: bool = False
    experimental_undefined_name_filter: bool = False
    experimental_oracle_fail_fast: bool = False
    experimental_arity_filter: bool = False
    experimental_oracle_batch: bool = False
    experimental_oracle_pytest_stub: bool = False
    oracle_batch_size: int = 10
    experimental_preset: str | None = None

    def __post_init__(self) -> None:
        # Fail fast at construction with exactly the rules/messages
        # propose_slotfill_repair enforces for loose kwargs (shared
        # _validate_option_values; no new restriction), instead of
        # surfacing only after corpus preparation at propose time.
        _validate_option_values(self.to_kwargs())

    def to_kwargs(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in _OPTION_FIELDS}

    @classmethod
    def from_kwargs(cls, **kwargs: Any) -> SlotfillOptions:
        unknown = sorted(set(kwargs) - set(_OPTION_FIELDS))
        if unknown:
            raise ValueError(f"unknown SlotfillOptions keys: {unknown}")
        return cls(**kwargs)

    def replace(self, **changes: Any) -> SlotfillOptions:
        unknown = sorted(set(changes) - set(_OPTION_FIELDS))
        if unknown:
            raise ValueError(f"unknown SlotfillOptions keys: {unknown}")
        return SlotfillOptions(**{**self.to_kwargs(), **changes})


_OPTION_FIELDS = ("timeout_seconds", "max_candidates", "experimental_score_band_rerank", "rerank_pool_size", "rerank_depth_cap", "rerank_head_cap", "experimental_operator_negation", "experimental_arithmetic", "experimental_transposition", "experimental_off_by_one", "experimental_off_by_one_late_slot", "experimental_not_toggle_late_slot", "experimental_antonym_late_slot", "experimental_sign_toggle_late_slot", "experimental_index_toggle_late_slot", "experimental_sorted_toggle_late_slot", "experimental_ternary_swap_late_slot", "experimental_len_toggle_late_slot", "experimental_abs_toggle_late_slot", "experimental_round_toggle_late_slot", "experimental_strip_toggle_late_slot", "experimental_kind_round_robin", "experimental_min_edit_rerank", "experimental_line_round_robin", "experimental_kind_rr_head10", "experimental_kind_line_rr_head10", "experimental_kind_cap_head10", "experimental_oracle_feedback_rerank", "experimental_exception_feedback_rerank", "experimental_crash_demote_rerank", "experimental_diversity_rerank", "experimental_undefined_name_filter", "experimental_oracle_fail_fast", "experimental_arity_filter", "experimental_oracle_batch", "experimental_oracle_pytest_stub", "oracle_batch_size", "experimental_preset")

_RERANK_FIELDS = (
    "experimental_score_band_rerank", "experimental_kind_round_robin",
    "experimental_min_edit_rerank", "experimental_line_round_robin",
    "experimental_kind_rr_head10", "experimental_kind_line_rr_head10",
    "experimental_kind_cap_head10", "experimental_oracle_feedback_rerank",
    "experimental_exception_feedback_rerank",
    "experimental_crash_demote_rerank", "experimental_diversity_rerank")


def _validate_option_values(values: dict[str, Any]) -> None:
    """Fail-closed option rules, shared by SlotfillOptions/propose.

    ``values`` is the pre-preset-expansion configuration. Rules and
    messages are exactly the ones propose_slotfill_repair enforced
    inline before this consolidation (gate research/slotfill/
    options_validation_e2e.py).
    """
    preset = values["experimental_preset"]
    if preset is not None:
        if preset not in ("head10_batch25", "batch25"):
            raise ValueError(
                f"unknown experimental_preset {preset!r}; "
                "only 'head10_batch25' and 'batch25' exist")
        explicit = [name for name in _OPTION_FIELDS
                    if name.startswith("experimental_")
                    and name != "experimental_preset" and values[name]]
        if explicit or values["oracle_batch_size"] != 10 \
                or values["rerank_pool_size"] != 100 \
                or values["rerank_depth_cap"] != 0 \
                or values["rerank_head_cap"] != 0:
            raise ValueError(
                "experimental_preset cannot combine with explicit "
                "experimental flags or non-default batch/pool sizing")
    for name, low, high in (
            ("max_candidates", 1, _MAX_CANDIDATES),
            ("rerank_pool_size", 1, _MAX_CANDIDATES),
            ("oracle_batch_size", 1, 50)):
        value = values[name]
        if isinstance(value, bool) or not isinstance(value, int) \
                or not low <= value <= high:
            raise ValueError(
                f"{name} must be an integer between {low} and {high}")
    for name in ("rerank_depth_cap", "rerank_head_cap"):
        value = values[name]
        if isinstance(value, bool) or not isinstance(value, int) \
                or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    if sum(bool(values[name]) for name in _RERANK_FIELDS) > 1:
        # Previously the first matching branch silently won and the
        # other re-rank was ignored; fail closed instead.
        raise ValueError(
            "re-rank components are mutually exclusive; enable at "
            "most one of score_band/kind_round_robin/min_edit/"
            "line_round_robin/kind_rr_head10/kind_line_rr_head10/"
            "kind_cap_head10/feedback/diversity")
    if values["experimental_oracle_batch"] and any(
            values[name] for name in _OPTION_FIELDS
            if name.endswith("_late_slot")):
        raise ValueError(
            "experimental_oracle_batch combines with any single "
            "re-rank component; it cannot combine with late-slot "
            "components")


def propose_slotfill_repair(
    instance: SkillInstance,
    corpus: Sequence[str] | PreparedSlotfillCorpus,
    *,
    confirm: bool = False,
    timeout_seconds: int = 30,
    max_candidates: int = _MAX_CANDIDATES,
    experimental_score_band_rerank: bool = False,
    rerank_pool_size: int = 100,
    rerank_depth_cap: int = 0,
    rerank_head_cap: int = 0,
    experimental_operator_negation: bool = False,
    experimental_arithmetic: bool = False,
    experimental_transposition: bool = False,
    experimental_off_by_one: bool = False,
    experimental_off_by_one_late_slot: bool = False,
    experimental_not_toggle_late_slot: bool = False,
    experimental_antonym_late_slot: bool = False,
    experimental_sign_toggle_late_slot: bool = False,
    experimental_index_toggle_late_slot: bool = False,
    experimental_sorted_toggle_late_slot: bool = False,
    experimental_ternary_swap_late_slot: bool = False,
    experimental_len_toggle_late_slot: bool = False,
    experimental_abs_toggle_late_slot: bool = False,
    experimental_round_toggle_late_slot: bool = False,
    experimental_strip_toggle_late_slot: bool = False,
    experimental_kind_round_robin: bool = False,
    experimental_min_edit_rerank: bool = False,
    experimental_line_round_robin: bool = False,
    experimental_kind_rr_head10: bool = False,
    experimental_kind_line_rr_head10: bool = False,
    experimental_kind_cap_head10: bool = False,
    experimental_oracle_feedback_rerank: bool = False,
    experimental_exception_feedback_rerank: bool = False,
    experimental_crash_demote_rerank: bool = False,
    experimental_diversity_rerank: bool = False,
    experimental_undefined_name_filter: bool = False,
    experimental_oracle_fail_fast: bool = False,
    experimental_arity_filter: bool = False,
    experimental_oracle_batch: bool = False,
    experimental_oracle_pytest_stub: bool = False,
    oracle_batch_size: int = 10,
    experimental_preset: str | None = None,
    options: SlotfillOptions | None = None,
) -> dict[str, Any]:
    """Search mold/slot single-line candidates; only a verified one is proposed.

    ``options`` (opt-in, default None) is a ``SlotfillOptions``
    carrying every kwarg below except ``confirm``; combining it with
    any non-default explicit kwarg raises ValueError (fail-closed)
    and the result records ``options`` as a dict (None otherwise;
    gate research/slotfill/slotfill_options_e2e.py). The result also
    always records ``effective_options``: the resolved configuration
    after preset expansion, whichever way it was passed (loose
    kwargs, ``options=``, or preset), so stub+batch25+prepared
    composition is auditable without a new named preset (gate
    research/slotfill/composed_cost_e2e.py).
    ``corpus`` is a sequence of Python sources, or a
    ``PreparedSlotfillCorpus`` from ``prepare_slotfill_corpus`` to
    reuse one preparation across instances (identical generation,
    result records ``corpus_prepared``/``corpus_fingerprint``; gate
    research/slotfill/prepared_corpus_e2e.py).

    ``experimental_score_band_rerank`` (opt-in, default off; see
    aurix.evaluation.experimental_rerank for the honest evidence:
    OOS gain only at budget 25, none at 50/100, gate FALHOU) first
    generates up to ``rerank_pool_size`` candidates in default order
    without oracle calls, re-ranks them by score bands, then verifies
    in that order up to ``max_candidates``. Generation is cheap, the
    oracle is the budget. Default pool 100: integrated OOS measurement
    showed pool 300 destroys the tight-budget gain (see
    experimental_rerank). ``rerank_depth_cap`` > 0 caps how many
    candidates per score band join the round-robin head (rest keep
    default order); 0 = uncapped PR #122 rule. If the re-ranked pool
    verifies nothing and budget remains, search continues past the pool
    in default order (``rerank_continuation_tried`` counts those oracle
    executions), so opting in never truncates coverage vs default.
    Default ordering is untouched when the component is off.
    ``experimental_operator_negation`` (opt-in, default off) adds the
    operator-negation generation family (see
    ``_operator_negation_candidates``) as its own stream; off, the
    generated candidate set and order are exactly the default ones.
    ``experimental_arithmetic`` (opt-in, default off) likewise adds the
    arithmetic-operator family (see ``_arithmetic_candidates``), and
    ``experimental_transposition`` the operand/argument transposition
    family (see ``_transposition_candidates``), and
    ``experimental_off_by_one`` the integer +/-1 family at rank 5, cap 1/line
    (see ``_off_by_one_candidates``); ``experimental_off_by_one_late_slot``
    schedules that family only into positions 41,43,45,47,49 (first 40
    exactly default; not combined with the re-rank path).
    ``experimental_not_toggle_late_slot`` schedules the unary-not toggle
    family (see ``_not_toggle_candidates``) into the same late slots, and
    ``experimental_antonym_late_slot`` the antonym-call family (see
    ``_antonym_candidates``), and ``experimental_sign_toggle_late_slot``
    the sign-toggle family (see ``_sign_toggle_candidates``), and
    ``experimental_index_toggle_late_slot`` the index-toggle family
    (see ``_index_toggle_candidates``), and
    ``experimental_sorted_toggle_late_slot`` the sorted-toggle family
    (see ``_sorted_toggle_candidates``), and
    ``experimental_ternary_swap_late_slot`` the ternary branch-swap
    family (see ``_ternary_swap_candidates``), and
    ``experimental_len_toggle_late_slot`` the len-toggle family
    (see ``_len_toggle_candidates``), and
    ``experimental_abs_toggle_late_slot`` the abs-toggle family
    (see ``_abs_toggle_candidates``), and
    ``experimental_round_toggle_late_slot`` the round-toggle family
    (see ``_round_toggle_candidates``), and
    ``experimental_strip_toggle_late_slot`` the strip-toggle family
    (see ``_strip_toggle_candidates``).
    ``experimental_kind_round_robin`` (opt-in, default off) generates the
    first 100 candidates in default order without oracle calls, reorders
    them round-robin by ``kind`` (see ``_kind_round_robin``), then
    verifies up to ``max_candidates``; past the pool it continues in
    default order. No new candidates; default order untouched when off.
    ``experimental_min_edit_rerank`` (opt-in, default off) likewise
    reorders the first 100 by token edit distance vs the original line
    (see ``_min_edit_rerank``), then continues in default order.
    ``experimental_line_round_robin`` (opt-in, default off) likewise
    reorders the first 100 round-robin by ``line_index``.
    ``experimental_kind_rr_head10`` (opt-in, default off) keeps the
    first 10 of the pool in exact default order (head protection
    against round-robin dilution of an early correct candidate) and
    reorders positions 11-100 round-robin by ``kind``. The re-rank
    pool honours ``rerank_pool_size`` (default 100, unchanged);
    larger pools widen coverage into the round-robin at dilution
    risk (pool200 held-out gate FALHOU 6=6: research/slotfill/
    kind_rr_head10_pool200_e2e.py).
    ``experimental_kind_line_rr_head10`` (opt-in, default off) is
    head10 with joint ``(kind, line_index)`` round-robin buckets in
    positions 11-100, so a single line cannot flood one kind
    (held-out gate FALHOU 6=6: research/slotfill/
    kind_line_rr_head10_e2e.py).
    ``experimental_kind_cap_head10`` (opt-in, default off) is head10
    plus a kind-RR tail capped at 8 plausible entries per kind;
    overflow/implausible entries defer behind the default-order
    continuation, so fresh candidates past the pool fill the budget
    instead of a flooding kind (``kind_cap_deferred`` /
    ``kind_cap_continuation_tried`` count both; held-out gate:
    research/slotfill/kind_cap_head10_e2e.py).
    ``experimental_diversity_rerank`` (opt-in, default off) likewise
    reorders the first 100 by greedy max-min token-set diversity
    (see ``_diversity_rerank``), then continues in default order.
    ``experimental_undefined_name_filter`` (opt-in, default off) is
    static elimination, not re-ranking or new generation: candidates
    whose always-evaluated Load name is bound nowhere (see
    ``_undefined_name_candidate``) are skipped without consuming the
    oracle budget, default order otherwise preserved. Guarded by
    ``_static_filter_context``; applies to the default stream only
    (late-slot specs bypass it).
    ``experimental_oracle_fail_fast`` (opt-in, default off) stops each
    candidate oracle run at its first failing test (see
    ``_run_oracle_detailed``); baseline and spectrum runs are
    unchanged, candidate verdicts are equivalent, and
    ``oracle_test_executions`` counts executed tests either way.
    ``experimental_oracle_batch`` (opt-in, default off) verifies up to
    ``oracle_batch_size`` candidates per subprocess (see
    ``_run_oracle_batch``): same order, same stop-at-first-pass, same
    verdicts, fewer interpreter startups; ``oracle_subprocess_launches``
    counts candidate-oracle subprocesses either way (baseline/spectrum
    excluded). Candidates are generated a batch ahead, so skipped
    invalid/equivalent counters may include entries past a passing
    candidate. Combines with any single re-rank component
    (score-band, kind/min-edit/line/head10/diversity: same
    re-ranked order, batched verification, continuation included;
    kind-rr/head10 + batch25 held-out gate in research/slotfill/
    oracle_batch_other_reranks_e2e.py, the other three only unit
    equality -- their own gates FALHARAM); combining with a
    late-slot component, or enabling two re-ranks at once, raises
    ValueError instead of silently ignoring (fail-closed).
    ``oracle_batch_size`` larger than the default 10 cuts launches and
    micro wall further (25/50 measured, research/slotfill/
    oracle_batch_size_e2e.py; size25 held-out r8-r14 also PASSOU its
    pre-registered gate: launches 25/24 vs 61/58 at size10 exact
    ceil(calls/25), paired equality + anchor, median wall ratios
    0.787/0.945 -- oracle_batch_size25_heldout_e2e.py) but widens
    the crash blast radius: a
    hard crash falls back to individual runs for the whole batch
    (launches 1+size; hangs are per-candidate SIGALRM, no fallback),
    so 10 stays the opt-in default and larger is explicit.
    ``experimental_preset="head10_batch25"`` (opt-in, default None)
    names the approved combination -- kind-RR head10 re-rank
    (held-out @50 6>4) verified in batches of 25 (held-out gate
    PASSOU) -- instead of three loose flags;
    ``experimental_preset="batch25"`` names batches of 25 alone in
    default order (batch25 held-out gate PASSOU), instead of two
    loose flags. Unknown preset, or a preset combined with any
    explicit experimental flag / non-default batch or pool sizing,
    raises ValueError (fail-closed); the result records
    ``experimental_preset``. Gates: research/slotfill/
    preset_head10_batch25_e2e.py, preset_batch25_e2e.py.
    ``experimental_oracle_feedback_rerank`` (opt-in, default off)
    verifies the first 15 preset-order pool entries as a probe,
    reads how many oracle tests each passed, and reorders the
    untried pool by similarity to the best partial candidate
    (see ``_feedback_rerank``); probe candidates count against the
    budget exactly as in preset order.
    ``experimental_exception_feedback_rerank`` (opt-in, default off)
    is the same probe shape but the signal is the exception TYPE of
    each failure, not test counts (see
    ``_exception_feedback_rerank``): all-AssertionError probes rank
    above mixed, above crash-only; no assertion signal leaves the
    order untouched.
    ``experimental_crash_demote_rerank`` (opt-in, default off) is
    the demote-only inverse of exception feedback (see
    ``_crash_demote_rerank``): same probe15 preset order, but only
    near-duplicates of crash-only probes are demoted to the end of
    their plausibility tier, preset relative order preserved and
    nobody promoted by similarity.
    ``experimental_oracle_pytest_stub`` (opt-in, default off) installs
    the minimal raises/fail stub in every oracle runner (baseline,
    spectrum, candidates, batch) WITHOUT importing the real pytest
    (~0.3s CPU per launch; gate research/slotfill/
    oracle_pytest_stub_e2e.py); source/test_source using any other
    pytest attribute raises ValueError before any launch
    (fail-closed), and a candidate line importing pytest receives the
    stub. Default still imports the real pytest when available.
    ``experimental_arity_filter`` (opt-in, default off) is static
    elimination like the undefined-name filter, with the known-arity
    rule (see ``_arity_candidate``): impossible-arity calls to local
    module functions or tabled builtins are skipped without oracle
    budget, default order otherwise preserved.
    """
    if options is not None:
        if not isinstance(options, SlotfillOptions):
            raise ValueError("options must be a SlotfillOptions or None")
        _defaults = SlotfillOptions()
        _locals = locals()
        _explicit = [name for name in _OPTION_FIELDS
                     if _locals[name] != getattr(_defaults, name)]
        if _explicit:
            raise ValueError(
                "options cannot combine with explicit non-default "
                f"kwargs: {_explicit}")
        timeout_seconds = options.timeout_seconds
        max_candidates = options.max_candidates
        experimental_score_band_rerank = options.experimental_score_band_rerank
        rerank_pool_size = options.rerank_pool_size
        rerank_depth_cap = options.rerank_depth_cap
        rerank_head_cap = options.rerank_head_cap
        experimental_operator_negation = options.experimental_operator_negation
        experimental_arithmetic = options.experimental_arithmetic
        experimental_transposition = options.experimental_transposition
        experimental_off_by_one = options.experimental_off_by_one
        experimental_off_by_one_late_slot = (
            options.experimental_off_by_one_late_slot)
        experimental_not_toggle_late_slot = (
            options.experimental_not_toggle_late_slot)
        experimental_antonym_late_slot = options.experimental_antonym_late_slot
        experimental_sign_toggle_late_slot = (
            options.experimental_sign_toggle_late_slot)
        experimental_index_toggle_late_slot = (
            options.experimental_index_toggle_late_slot)
        experimental_sorted_toggle_late_slot = (
            options.experimental_sorted_toggle_late_slot)
        experimental_ternary_swap_late_slot = (
            options.experimental_ternary_swap_late_slot)
        experimental_len_toggle_late_slot = (
            options.experimental_len_toggle_late_slot)
        experimental_abs_toggle_late_slot = (
            options.experimental_abs_toggle_late_slot)
        experimental_round_toggle_late_slot = (
            options.experimental_round_toggle_late_slot)
        experimental_strip_toggle_late_slot = (
            options.experimental_strip_toggle_late_slot)
        experimental_kind_round_robin = options.experimental_kind_round_robin
        experimental_min_edit_rerank = options.experimental_min_edit_rerank
        experimental_line_round_robin = options.experimental_line_round_robin
        experimental_kind_rr_head10 = options.experimental_kind_rr_head10
        experimental_kind_line_rr_head10 = (
            options.experimental_kind_line_rr_head10)
        experimental_kind_cap_head10 = options.experimental_kind_cap_head10
        experimental_oracle_feedback_rerank = (
            options.experimental_oracle_feedback_rerank)
        experimental_exception_feedback_rerank = (
            options.experimental_exception_feedback_rerank)
        experimental_crash_demote_rerank = (
            options.experimental_crash_demote_rerank)
        experimental_diversity_rerank = options.experimental_diversity_rerank
        experimental_undefined_name_filter = (
            options.experimental_undefined_name_filter)
        experimental_oracle_fail_fast = options.experimental_oracle_fail_fast
        experimental_arity_filter = options.experimental_arity_filter
        experimental_oracle_batch = options.experimental_oracle_batch
        experimental_oracle_pytest_stub = (
            options.experimental_oracle_pytest_stub)
        oracle_batch_size = options.oracle_batch_size
        experimental_preset = options.experimental_preset
    _locals = locals()
    _validate_option_values(
        {name: _locals[name] for name in _OPTION_FIELDS})
    if experimental_preset is not None:
        if experimental_preset == "head10_batch25":
            experimental_kind_rr_head10 = True
        experimental_oracle_batch = True
        oracle_batch_size = 25
    prepared_corpus = (
        corpus if isinstance(corpus, PreparedSlotfillCorpus) else None)
    if prepared_corpus is not None:
        corpus = prepared_corpus.corpus
    if not confirm:
        raise PermissionError(
            "Explicit confirmation is required for slot-fill search because "
            "it executes the instance oracle tests per candidate"
        )
    if not corpus:
        raise ValueError("Slot-fill search requires a non-empty corpus")
    # Resolved configuration actually used (post preset expansion),
    # recorded in the result whichever way it was passed -- loose
    # kwargs, SlotfillOptions, or preset -- so a run is reproducible
    # from its result alone. Recording only; search is untouched.
    _locals = locals()
    effective_options = {name: _locals[name] for name in _OPTION_FIELDS}
    if experimental_oracle_pytest_stub:
        _validate_pytest_stub(instance)
    baseline_passed, baseline_stderr, _baseline_executed, _bp, _bn = (
        _run_oracle_detailed(instance, instance.source, timeout_seconds,
                             pytest_stub=experimental_oracle_pytest_stub))
    result: dict[str, Any] = {
        "instance_id": instance.instance_id,
        "baseline_passed": baseline_passed,
        "candidates_tried": 0,
        "candidates_skipped_invalid": 0,
        "candidates_skipped_equivalent": 0,
        "composed_candidates_tried": 0,
        "anchored_candidates_tried": 0,
        "anchored_pair_candidates_tried": 0,
        "helper_candidates_tried": 0,
        "deletion_candidates_tried": 0,
        "condition_extension_candidates_tried": 0,
        "ingredient_candidates_tried": 0,
        "operator_negation_candidates_tried": 0,
        "experimental_operator_negation": bool(
            experimental_operator_negation),
        "arithmetic_candidates_tried": 0,
        "experimental_arithmetic": bool(experimental_arithmetic),
        "transposition_candidates_tried": 0,
        "experimental_transposition": bool(experimental_transposition),
        "off_by_one_candidates_tried": 0,
        "experimental_off_by_one": bool(experimental_off_by_one),
        "experimental_off_by_one_late_slot": bool(
            experimental_off_by_one_late_slot),
        "not_toggle_candidates_tried": 0,
        "experimental_not_toggle_late_slot": bool(
            experimental_not_toggle_late_slot),
        "antonym_candidates_tried": 0,
        "experimental_antonym_late_slot": bool(
            experimental_antonym_late_slot),
        "sign_toggle_candidates_tried": 0,
        "experimental_sign_toggle_late_slot": bool(
            experimental_sign_toggle_late_slot),
        "index_toggle_candidates_tried": 0,
        "experimental_index_toggle_late_slot": bool(
            experimental_index_toggle_late_slot),
        "sorted_toggle_candidates_tried": 0,
        "experimental_sorted_toggle_late_slot": bool(
            experimental_sorted_toggle_late_slot),
        "ternary_swap_candidates_tried": 0,
        "experimental_ternary_swap_late_slot": bool(
            experimental_ternary_swap_late_slot),
        "len_toggle_candidates_tried": 0,
        "experimental_len_toggle_late_slot": bool(
            experimental_len_toggle_late_slot),
        "abs_toggle_candidates_tried": 0,
        "experimental_abs_toggle_late_slot": bool(
            experimental_abs_toggle_late_slot),
        "round_toggle_candidates_tried": 0,
        "experimental_round_toggle_late_slot": bool(
            experimental_round_toggle_late_slot),
        "strip_toggle_candidates_tried": 0,
        "experimental_strip_toggle_late_slot": bool(
            experimental_strip_toggle_late_slot),
        "type_implausible_candidates_tried": 0,
        "spectrum_failing_tests": 0,
        "spectrum_passing_tests": 0,
        "localized_lines": 0,
        "spectrum_empty_reason": None,
        "localization_source": "none",
        # Per-candidate log for offline re-ranking (research/offline-
        # verifier-rerank): one record per oracle execution, in tried
        # order. Pre-registered failure: len != candidates_tried, order
        # not 1..n, scores increasing, or a verified proposal whose last
        # record is not the sole correct one. Prefix only: search stops
        # at the first correct candidate / budget, so untried generated
        # candidates have no label and are not logged as correct=False.
        "candidate_records": [],
        "experimental_preset": experimental_preset,
        "options": options.to_kwargs() if options is not None else None,
        "effective_options": effective_options,
        "corpus_prepared": prepared_corpus is not None,
        "corpus_fingerprint": (
            prepared_corpus.fingerprint if prepared_corpus else None),
        "experimental_kind_rr_head10": bool(experimental_kind_rr_head10),
        "experimental_kind_line_rr_head10": bool(
            experimental_kind_line_rr_head10),
        "experimental_kind_cap_head10": bool(experimental_kind_cap_head10),
        "kind_cap_deferred": 0,
        "kind_cap_continuation_tried": 0,
        "experimental_oracle_feedback_rerank": bool(
            experimental_oracle_feedback_rerank),
        "feedback_probe_tried": 0,
        "feedback_best_passed": 0,
        "feedback_reordered": 0,
        "experimental_exception_feedback_rerank": bool(
            experimental_exception_feedback_rerank),
        "exception_probe_tried": 0,
        "exception_best_tier": 0,
        "exception_assert_probes": 0,
        "exception_reordered": 0,
        "experimental_crash_demote_rerank": bool(
            experimental_crash_demote_rerank),
        "crash_probe_tried": 0,
        "crash_probes": 0,
        "crash_demoted": 0,
        "experimental_diversity_rerank": bool(experimental_diversity_rerank),
        "experimental_undefined_name_filter": bool(
            experimental_undefined_name_filter),
        "undefined_name_skipped": 0,
        "experimental_oracle_fail_fast": bool(experimental_oracle_fail_fast),
        "oracle_test_executions": 0,
        "experimental_arity_filter": bool(experimental_arity_filter),
        "arity_skipped": 0,
        "experimental_oracle_batch": bool(experimental_oracle_batch),
        "experimental_oracle_pytest_stub": bool(
            experimental_oracle_pytest_stub),
        "oracle_batch_size": oracle_batch_size,
        "oracle_subprocess_launches": 0,
        "experimental_score_band_rerank": bool(experimental_score_band_rerank),
        "rerank_pool_generated": 0,
        "rerank_depth_cap": rerank_depth_cap,
        "rerank_head_cap": rerank_head_cap,
        "rerank_continuation_tried": 0,
        "proposal": None,
        "proposal_kind": None,
        "proposal_line": None,
        "status": "already_passing" if baseline_passed else "no_verified_candidate",
    }
    if baseline_passed:
        return result

    spectrum, failing_tests, passing_tests, empty_reason = _spectrum_scores(
        instance, timeout_seconds,
        pytest_stub=experimental_oracle_pytest_stub
    )
    result["spectrum_failing_tests"] = failing_tests
    result["spectrum_passing_tests"] = passing_tests
    result["spectrum_empty_reason"] = empty_reason
    if spectrum:
        result["localization_source"] = "spectrum"
    else:
        spectrum = _traceback_scores(baseline_stderr, instance)
        if spectrum:
            result["localization_source"] = "traceback"
    result["localized_lines"] = len(spectrum)

    if prepared_corpus is not None:
        molds = list(prepared_corpus.molds)
        frequencies = Counter(dict(prepared_corpus.frequencies))
    else:
        molds, frequencies = _molds_and_frequencies(corpus)
    recall_counters = None
    if prepared_corpus is not None and (
            prepared_corpus.corpus_string_literals
            or prepared_corpus.corpus_number_literals):
        recall_counters = (
            Counter(dict(prepared_corpus.corpus_string_literals)),
            Counter(dict(prepared_corpus.corpus_number_literals)))
    values = _recall_values(instance.source, corpus, instance.test_source,
                            corpus_counters=recall_counters)
    test_strings, test_numbers = _assert_literals(instance.test_source)
    exception_names = list(
        dict.fromkeys(
            re.findall(r"\b([A-Z]\w*(?:Error|Exception))\b", instance.test_source)
            + list(_BUILTIN_EXCEPTIONS)
        )
    )
    lines = instance.source.splitlines(keepends=True)
    tried_sources: set[str] = set()
    # Canonical keys already known to fail: every original line (the
    # baseline oracle run just failed, so a quote-style copy or identity
    # variant of the defective line cannot pass either), plus each
    # candidate as it is tried.
    tried_equivalent: set[tuple[int, str]] = {
        (index, _canonical_line_key(line)) for index, line in enumerate(lines)
    }

    # Corpus frequency is a structural prior: common line shapes are more
    # plausible repairs than one-off shapes with the same literal overlap.
    if prepared_corpus is not None:
        document_frequency = Counter(
            dict(prepared_corpus.document_frequency))
    else:
        # IDF weights: sharing a rare attribute/keyword with the target
        # line is stronger structural evidence than sharing "(" or ".".
        document_frequency = Counter()
        for mold in molds:
            document_frequency.update(mold.literal_tokens)
    total_molds = max(len(molds), 1)

    all_fragments = (list(prepared_corpus.fragments) if prepared_corpus
                     else extract_fragments(molds, frequencies))
    donor_fragments = tuple(
        [
            fragment
            for fragment in all_fragments
            if fragment.kind == "binary_operator"
        ]
        + [
            fragment
            for fragment in all_fragments
            if fragment.kind == "attribute_call"
        ][:_MAX_ATTRIBUTE_FRAGMENTS]
    )
    # Bare attribute access (``.name``) is an anchored-insertion donor
    # only; splicing it into mold composition would flood that stream.
    anchored_donor_fragments = [
        fragment
        for fragment in all_fragments
        if fragment.kind == "attribute_call"
    ][:_MAX_ATTRIBUTE_FRAGMENTS] + [
        fragment
        for fragment in all_fragments
        if fragment.kind == "attribute_access"
    ][:_MAX_ATTRIBUTE_ACCESS_FRAGMENTS]
    single_mold_shapes = (
        set(prepared_corpus.single_mold_shapes) if prepared_corpus
        else {"".join(mold.parts) for mold in molds})
    intent_words: set[str] = set()
    try:
        target_tree = ast.parse(instance.source)
    except SyntaxError:
        target_tree = None
    if target_tree is not None:
        for node in ast.walk(target_tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)):
                docstring = ast.get_docstring(node)
                if docstring:
                    intent_words.update(re.findall(r"[a-z]+", docstring.lower()))
    # Identifier-shaped assert literals are specification too: an
    # expected key such as 'snapshot_name' names the attribute a repair
    # may need (.name). Free-text expected values ('hello-world', paths)
    # name no operation and are not intent. Assert intent reorders only
    # anchored fragments, not mold composition (measured flood there).
    anchored_intent_words = set(intent_words)
    for literal in test_strings:
        if re.fullmatch(r"['\"][A-Za-z_][A-Za-z0-9_]*['\"]", literal):
            anchored_intent_words.update(re.findall(r"[a-z]+", literal.lower()))

    # Memoised by attribute (intent_memo_e2e): intent_words and
    # anchored_intent_words are fixed once built above, the result
    # depends only on fragment.attribute, and the composed sort /
    # entries / per-line anchored sort re-asked it ~12k times per
    # 3 proposes. Other word sets bypass the memo.
    _intent_memo: dict[tuple[str | None, bool], bool] = {}

    def fragment_intent(
        fragment: Fragment, words: set[str] | None = None
    ) -> bool:
        anchored = words is anchored_intent_words
        if words is None:
            words = intent_words
        elif not anchored and words is not intent_words:
            attribute = fragment.attribute
            return bool(
                attribute
                and len(attribute) >= 3
                and any(
                    len(word) >= 3
                    and (attribute in word or word in attribute)
                    for word in words
                )
            )
        key = (fragment.attribute, anchored)
        cached = _intent_memo.get(key)
        if cached is None:
            attribute = fragment.attribute
            cached = bool(
                attribute
                and len(attribute) >= 3
                and any(
                    len(word) >= 3
                    and (attribute in word or word in attribute)
                    for word in words
                )
            )
            _intent_memo[key] = cached
        return cached

    def composition_penalty(fragment: Fragment) -> int:
        return _COMPOSITION_PENALTY - (
            _INTENT_BONUS if fragment_intent(fragment) else 0
        )

    # IDF weights precomputed once per propose (same float
    # expression as the per-token math.log it replaces; tokens
    # absent from the corpus -- target-line molds -- keep the
    # df=0 weight). Gate: rank_consolidation_e2e.
    token_weights = {
        token: math.log((total_molds + 1) / (count + 1)) + 1.0
        for token, count in document_frequency.items()
    }
    unseen_token_weight = math.log(total_molds + 1) + 1.0

    def statement_kind(text: str) -> str:
        head = text.strip().split(" ")[0].rstrip(":") if text.strip() else ""
        return head if keyword.iskeyword(head) else "expr"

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
    # Anchored order does not depend on the line; sort once
    # (intent_memo_e2e) instead of per eligible line.
    anchored_fragments = sorted(
        anchored_donor_fragments,
        # Intent-named fragments first; then attribute calls before
        # bare accesses (measured: interleaving accesses by frequency
        # delayed the .lower() insertion and cost +27 candidates on
        # the _is_ignored history target), frequency within each.
        key=lambda fragment: (
            not fragment_intent(fragment, anchored_intent_words),
            fragment.kind != "attribute_call",
            -fragment.frequency,
            fragment.shape,
        ),
    )
    scope_helpers = _scope_helpers(instance.source)
    scope_signatures = _scope_helper_signatures(instance.source)
    scope_constants = _scope_constants(instance.source)
    streams: list[dict[str, Any]] = []
    late_specs: list[dict[str, Any]] = []
    for line_index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(
            ('"""', "'''", "#", "def ", "class ", "import ", "from ")
        ):
            continue
        target_tokens = frozenset(re.findall(r"[A-Za-z_]\w*|[^\w\s]", line))
        typed_target = _typed_tokens(line.strip())
        kind = statement_kind(line)

        rank_cache: dict[
            tuple[Mold, int, int | None],
            tuple[int, float, int, int, tuple[str, ...]]] = {}

        def rank_key(
            mold: Mold,
            *,
            distance_penalty: int = 0,
            frequency: int | None = None,
        ) -> tuple[int, float, int, int, tuple[str, ...]]:
            # sorted() computes each key once, but entries below
            # re-asked for the top/composed keys; cache per line.
            cache_key = (mold, distance_penalty, frequency)
            cached = rank_cache.get(cache_key)
            if cached is not None:
                return cached
            overlap = mold.literal_tokens & target_tokens
            key = (
                _structural_distance(mold, typed_target) + distance_penalty,
                -sum(token_weights.get(token, unseen_token_weight)
                     for token in overlap),
                -(frequencies[mold] if frequency is None else frequency),
                len(mold.slot_types),
                mold.parts,
            )
            rank_cache[cache_key] = key
            return key

        ranked = sorted(
            (
                mold
                for mold in molds
                if mold.statement_kind == kind
                and mold.literal_tokens & target_tokens
            ),
            key=rank_key,
        )
        indent = line[: len(line) - len(line.lstrip())]
        # Two-mold composition: splice donor fragments into the target
        # line's own shape and the top-ranked corpus molds. Composed molds
        # that merely reproduce an existing single mold are dropped (the
        # single stream already covers them) and the rest compete in the
        # same ranked stream under the same budget, with a distance
        # penalty so composition only wins when it is structurally closer.
        bases = list(ranked[:_MAX_BASE_MOLDS_FOR_COMPOSITION])
        target_mold = extract_mold(line)
        if target_mold is not None and target_mold not in bases:
            bases.append(target_mold)
        target_attributes = set(re.findall(r"\.([A-Za-z_]\w*)\s*\(", line))
        composed: dict[str, tuple[Mold, Fragment]] = {}
        for base in bases:
            for mold, fragment in _compose_molds(
                base, donor_fragments, internal=base == target_mold
            ):
                shape = "".join(mold.parts)
                if shape in single_mold_shapes:
                    continue
                if not target_attributes <= mold.call_attributes:
                    continue  # additive only: keep the existing chain calls
                existing = composed.get(shape)
                if existing is None or fragment.frequency > existing[1].frequency:
                    composed[shape] = (mold, fragment)
        composed_ranked = sorted(
            composed.values(),
            key=lambda item: rank_key(
                item[0],
                distance_penalty=composition_penalty(fragment),
                frequency=item[1].frequency,
            ),
        )[:_MAX_COMPOSED_PER_LINE]
        entries: list[tuple[tuple[int, float, int, int, tuple[str, ...]], Mold, str]] = [
            (rank_key(mold), mold, "single_mold")
            for mold in ranked[:_MAX_MOLDS_PER_LINE]
        ] + [
            (
                rank_key(
                    mold,
                    distance_penalty=composition_penalty(fragment),
                    frequency=fragment.frequency,
                ),
                mold,
                "composed_molds",
            )
            for mold, fragment in composed_ranked
        ]
        entries.sort(key=lambda entry: entry[0])
        for mold_rank, (_key, mold, kind) in enumerate(entries):
            streams.append(
                {
                    "line_index": line_index,
                    "line": line,
                    "indent": indent,
                    "priority": line_priority(line_index, line),
                    "localization_penalty": round(
                        (1.0 - spectrum.get(line_index, 0.0))
                        * _LOCALIZATION_PENALTY
                    )
                    if spectrum
                    else 0,
                    "mold_rank": mold_rank,
                    "kind": kind,
                    "rendered": _LazyInstantiations(mold, values),
                    "next_combo": 0,
                }
            )
        # Anchored one-edit neighbours of this line (internal fragment
        # insertion / assert-literal substitution, values preserved).
        # They rank in a minimal-edit tier rather than by mold ordinal:
        # every other token is the original, unlike a mold instantiation
        # that re-rolls all slots. Docstring-intent fragments first.
        # Swap neighbours rank earlier than the other anchored edits:
        # finite, donor-free, single-token (see _SWAP_RANK). Two-edit
        # pairs rank behind the single edits (see _ANCHORED_PAIR_RANK).
        line_helpers = [
            name
            for name, first, last in sorted(
                scope_helpers,
                key=lambda helper: (
                    helper[0] in line,
                    not any(
                        part in anchored_intent_words
                        for part in helper[0].split("_")
                        if len(part) >= 3
                    ),
                ),
            )
            if not first <= line_index <= last
        ]
        line_signatures = [
            (name, positional, keywords)
            for name, first, last, positional, keywords in scope_signatures
            if not first <= line_index <= last
        ]
        line_scope_names = _scope_names(instance.source, line_index)
        condition_extensions = _condition_extension_candidates(
            line.strip(), line_helpers, scope_constants, line_scope_names
        )
        # Type-guard extensions are finite and anchored like swaps;
        # at the condition-extension tier the r13 shape-types pair was
        # generated but never reached inside the budget (10 of 32
        # tried), so they rank ahead of mold re-rolls, capped.
        # Only the connective that tightens the guard: ``or`` on a
        # negated guard, ``and`` on a positive one. The loosening
        # variants can never repair a guard that admits too much.
        tightening = (
            " or " if line.strip().startswith(("if not", "while not")) else " and "
        )
        type_guards = [
            c
            for c in condition_extensions
            if "isinstance(" in c and tightening in c
        ][:16]
        condition_extensions = [
            c for c in condition_extensions if "isinstance(" not in c
        ]
        for rendered, rank, stream_kind in (
            (_swap_candidates(line.strip()), _SWAP_RANK, "anchored_edit"),
            (
                _operator_negation_candidates(line.strip())
                if experimental_operator_negation else [],
                _OPERATOR_NEGATION_RANK,
                "operator_negation",
            ),
            (
                _arithmetic_candidates(line.strip())
                if experimental_arithmetic else [],
                _ARITHMETIC_RANK,
                "arithmetic_edit",
            ),
            (
                _transposition_candidates(line.strip())
                if experimental_transposition else [],
                _TRANSPOSITION_RANK,
                "transposition_edit",
            ),
            (
                _off_by_one_candidates(line.strip())
                if (experimental_off_by_one
                    or experimental_off_by_one_late_slot) else [],
                _OFF_BY_ONE_RANK,
                "off_by_one_edit",
            ),
            (
                _not_toggle_candidates(line.strip())
                if experimental_not_toggle_late_slot else [],
                _NOT_TOGGLE_RANK,
                "not_toggle_edit",
            ),
            (
                _antonym_candidates(line.strip())
                if experimental_antonym_late_slot else [],
                _ANTONYM_RANK,
                "antonym_edit",
            ),
            (
                _sign_toggle_candidates(line.strip())
                if experimental_sign_toggle_late_slot else [],
                _SIGN_TOGGLE_RANK,
                "sign_toggle_edit",
            ),
            (
                _index_toggle_candidates(line.strip())
                if experimental_index_toggle_late_slot else [],
                _INDEX_TOGGLE_RANK,
                "index_toggle_edit",
            ),
            (
                _sorted_toggle_candidates(line.strip())
                if experimental_sorted_toggle_late_slot else [],
                _SORTED_TOGGLE_RANK,
                "sorted_toggle_edit",
            ),
            (
                _ternary_swap_candidates(line.strip())
                if experimental_ternary_swap_late_slot else [],
                _TERNARY_SWAP_RANK,
                "ternary_swap_edit",
            ),
            (
                _len_toggle_candidates(line.strip())
                if experimental_len_toggle_late_slot else [],
                _LEN_TOGGLE_RANK,
                "len_toggle_edit",
            ),
            (
                _abs_toggle_candidates(line.strip())
                if experimental_abs_toggle_late_slot else [],
                _ABS_TOGGLE_RANK,
                "abs_toggle_edit",
            ),
            (
                _round_toggle_candidates(line.strip())
                if experimental_round_toggle_late_slot else [],
                _ROUND_TOGGLE_RANK,
                "round_toggle_edit",
            ),
            (
                _strip_toggle_candidates(line.strip())
                if experimental_strip_toggle_late_slot else [],
                _STRIP_TOGGLE_RANK,
                "strip_toggle_edit",
            ),
            (
                _literal_edit_candidates(line.strip(), test_strings, test_numbers),
                _LITERAL_RANK,
                "anchored_edit",
            ),
            (
                _helper_edit_candidates(line.strip(), line_helpers),
                _HELPER_RANK,
                "helper_edit",
            ),
            (
                _helper_signature_candidates(
                    line.strip(), line_signatures, line_scope_names
                ),
                _HELPER_RANK,
                "helper_edit",
            ),
            (type_guards, -4, "condition_extension"),
            (
                condition_extensions,
                _CONDITION_EXTENSION_RANK,
                "condition_extension",
            ),
            (
                _helper_condition_candidates(
                    line.strip(), line_signatures, line_scope_names
                ),
                _HELPER_RANK,
                "helper_edit",
            ),
            (
                _except_tuple_candidates(line.strip(), exception_names),
                _EXCEPT_RANK,
                "except_edit",
            ),
            (
                _guard_statement_candidates(
                    line.strip(),
                    line_helpers,
                    scope_constants,
                    line_scope_names,
                ),
                _GUARD_RANK,
                "guard_edit",
            ),
            (
                _ingredient_candidates(
                    line.strip(), scope_constants, line_scope_names
                ),
                _INGREDIENT_RANK,
                "ingredient_edit",
            ),
            (
                _deletion_candidates(line.strip()),
                _DELETION_RANK,
                "deletion_edit",
            ),
            (
                _none_default_candidates(line.strip()),
                _NONE_DEFAULT_RANK,
                "anchored_edit",
            ),
            (
                _anchored_candidates(
                    line, anchored_fragments, test_strings, swaps=False
                ),
                _ANCHORED_RANK,
                "anchored_edit",
            ),
            (
                _anchored_pair_candidates(line, anchored_fragments, test_strings),
                _ANCHORED_PAIR_RANK,
                "anchored_pair",
            ),
            (
                _cross_pair_candidates(line.strip(), line_helpers),
                _CROSS_PAIR_RANK,
                "anchored_pair",
            ),
        ):
            penalty = round(
                (1.0 - spectrum.get(line_index, 0.0)) * _LOCALIZATION_PENALTY
            ) if spectrum else 0
            if rendered and stream_kind in ("off_by_one_edit", "not_toggle_edit",
                                            "antonym_edit", "sign_toggle_edit", "index_toggle_edit",
                                            "sorted_toggle_edit",
                                            "ternary_swap_edit",
                                            "len_toggle_edit",
                                            "abs_toggle_edit",
                                            "round_toggle_edit",
                                            "strip_toggle_edit") and (
                    experimental_off_by_one_late_slot
                    or experimental_not_toggle_late_slot
                    or experimental_antonym_late_slot
                    or experimental_sign_toggle_late_slot
                    or experimental_index_toggle_late_slot
                    or experimental_sorted_toggle_late_slot
                    or experimental_ternary_swap_late_slot
                    or experimental_len_toggle_late_slot
                    or experimental_abs_toggle_late_slot
                    or experimental_round_toggle_late_slot
                    or experimental_strip_toggle_late_slot):
                # Held out of the heap; spent only in late slots below.
                late_specs.extend(
                    {"line_index": line_index, "line": line, "indent": indent,
                     "priority": line_priority(line_index, line),
                     "localization_penalty": penalty, "rendered": text,
                     "kind": stream_kind}
                    for text in rendered)
            elif rendered:
                streams.append(
                    {
                        "line_index": line_index,
                        "line": line,
                        "indent": indent,
                        "priority": line_priority(line_index, line),
                        "localization_penalty": penalty,
                        "mold_rank": rank,
                        "kind": stream_kind,
                        "rendered": rendered,
                        "next_combo": 0,
                    }
                )

    # Heap key: type-plausible candidates first (implausible ones are
    # demoted behind every plausible candidate, never excluded), then the
    # best-first (mold rank + combination + localization penalty)
    # interleave described above.
    heap: list[tuple[int, int, int, tuple[int, int], int, int]] = []

    def push(stream_id: int) -> None:
        stream = streams[stream_id]
        combo = stream["next_combo"]
        if combo < len(stream["rendered"]):
            heapq.heappush(
                heap,
                (
                    1 if (_type_implausible(stream["rendered"][combo]) or _degenerate(stream["rendered"][combo])) else 0,
                    stream["mold_rank"] + combo + stream["localization_penalty"],
                    combo,
                    stream["priority"],
                    stream["mold_rank"],
                    stream_id,
                ),
            )

    for stream_id in range(len(streams)):
        push(stream_id)

    def record_candidate(
            entry: dict[str, Any], correct: bool, executed: int) -> bool:
        result["candidates_tried"] += 1
        if entry["implausible"]:
            result["type_implausible_candidates_tried"] += 1
        if entry["kind"] == "composed_molds":
            result["composed_candidates_tried"] += 1
        if entry["kind"] == "anchored_edit":
            result["anchored_candidates_tried"] += 1
        if entry["kind"] == "anchored_pair":
            result["anchored_pair_candidates_tried"] += 1
        if entry["kind"] == "helper_edit":
            result["helper_candidates_tried"] += 1
        if entry["kind"] == "deletion_edit":
            result["deletion_candidates_tried"] += 1
        if entry["kind"] == "condition_extension":
            result["condition_extension_candidates_tried"] += 1
        if entry["kind"] == "ingredient_edit":
            result["ingredient_candidates_tried"] += 1
        if entry["kind"] == "operator_negation":
            result["operator_negation_candidates_tried"] += 1
        if entry["kind"] == "arithmetic_edit":
            result["arithmetic_candidates_tried"] += 1
        if entry["kind"] == "transposition_edit":
            result["transposition_candidates_tried"] += 1
        if entry["kind"] == "off_by_one_edit":
            result["off_by_one_candidates_tried"] += 1
        if entry["kind"] == "not_toggle_edit":
            result["not_toggle_candidates_tried"] += 1
        if entry["kind"] == "antonym_edit":
            result["antonym_candidates_tried"] += 1
        if entry["kind"] == "sign_toggle_edit":
            result["sign_toggle_candidates_tried"] += 1
        if entry["kind"] == "index_toggle_edit":
            result["index_toggle_candidates_tried"] += 1
        if entry["kind"] == "sorted_toggle_edit":
            result["sorted_toggle_candidates_tried"] += 1
        if entry["kind"] == "ternary_swap_edit":
            result["ternary_swap_candidates_tried"] += 1
        if entry["kind"] == "len_toggle_edit":
            result["len_toggle_candidates_tried"] += 1
        if entry["kind"] == "abs_toggle_edit":
            result["abs_toggle_candidates_tried"] += 1
        if entry["kind"] == "round_toggle_edit":
            result["round_toggle_candidates_tried"] += 1
        if entry["kind"] == "strip_toggle_edit":
            result["strip_toggle_candidates_tried"] += 1
        result["oracle_test_executions"] += executed
        # score = generator ordering score (higher tried earlier; heap
        # key scalarised, implausible tier dominates), NOT a verifier
        # score: offline re-ranking replaces it. cost = 1 oracle
        # execution, the budget unit candidates_tried counts.
        result["candidate_records"].append(
            {
                "order": result["candidates_tried"],
                "kind": entry["kind"],
                "line_index": entry["line_index"],
                "rendered": entry["rendered"],
                "score": entry["score"],
                "correct": correct,
                "cost": 1.0,
            }
        )
        if correct:
            result["proposal"] = entry["candidate"]
            result["proposal_line"] = entry["rendered"]
            result["proposal_kind"] = entry["kind"]
            result["status"] = "verified_proposal"
            return True
        return False

    def verify_candidate(entry: dict[str, Any], feedback_sink=None,
                         feedback_kind: str = "passed") -> bool:
        result["oracle_subprocess_launches"] += 1
        if feedback_sink is not None and feedback_kind == "exceptions":
            correct, _err, executed, _tp, _names, exc_names = (
                _run_oracle_detailed(
                    instance, entry["candidate"], timeout_seconds,
                    fail_fast=experimental_oracle_fail_fast,
                    pytest_stub=experimental_oracle_pytest_stub,
                    with_exceptions=True))
            feedback_sink.append((entry, exc_names))
        elif feedback_sink is not None:
            correct, _err, executed, tests_passed, names = (
                _run_oracle_detailed(
                    instance, entry["candidate"], timeout_seconds,
                    fail_fast=experimental_oracle_fail_fast,
                    pytest_stub=experimental_oracle_pytest_stub))
            feedback_sink.append((entry, tests_passed, names))
        else:
            correct, executed = _run_oracle_counted(
                instance, entry["candidate"], timeout_seconds,
                fail_fast=experimental_oracle_fail_fast,
                pytest_stub=experimental_oracle_pytest_stub)
        return record_candidate(entry, correct, executed)

    def verify_entries(entries_iter, on_record=None,
                       feedback_sink=None,
                       feedback_kind: str = "passed") -> str:
        """Verify entries in order until pass/budget/stream end.

        Returns "verified", "budget" or "exhausted". With
        experimental_oracle_batch, entries are pulled a batch ahead
        and verified in one subprocess per batch (same order, same
        stop-at-first-pass, same records); otherwise one subprocess
        per candidate, exactly as before. ``on_record`` fires per
        recorded candidate (not per generated-ahead entry).
        """
        it = iter(entries_iter)
        if not experimental_oracle_batch:
            # Pull-then-budget-check, exactly the pre-helper loops:
            # one entry past the budget is generated (skipped-counter
            # side effects included) and a stream ending exactly at
            # the budget is "exhausted", not "budget".
            while True:
                entry = next(it, None)
                if entry is None:
                    return "exhausted"
                if result["candidates_tried"] >= max_candidates:
                    return "budget"
                verified = verify_candidate(entry, feedback_sink,
                                            feedback_kind)
                if on_record is not None:
                    on_record()
                if verified:
                    return "verified"
        while result["candidates_tried"] < max_candidates:
            batch: list[dict[str, Any]] = []
            while (len(batch) < oracle_batch_size
                   and result["candidates_tried"] + len(batch)
                   < max_candidates):
                entry = next(it, None)
                if entry is None:
                    break
                batch.append(entry)
            if not batch:
                return "exhausted"
            outcomes, launches = _run_oracle_batch(
                instance, [e["candidate"] for e in batch],
                timeout_seconds, fail_fast=experimental_oracle_fail_fast,
                pytest_stub=experimental_oracle_pytest_stub,
                detailed=feedback_sink is not None
                and feedback_kind == "passed",
                exceptions=feedback_sink is not None
                and feedback_kind == "exceptions")
            result["oracle_subprocess_launches"] += launches
            for entry, outcome in zip(batch, outcomes):
                correct, executed = outcome[0], outcome[1]
                if feedback_sink is not None:
                    feedback_sink.append(
                        (entry, outcome[2])
                        if feedback_kind == "exceptions"
                        else (entry, outcome[2], outcome[3]))
                verified = record_candidate(entry, correct, executed)
                if on_record is not None:
                    on_record()
                if verified:
                    return "verified"
        return "budget"

    filter_context = (
        _static_filter_context(instance.source, instance.test_source)
        if experimental_undefined_name_filter else None)
    arity_context = (
        _arity_context(instance.source, instance.test_source)
        if experimental_arity_filter else None)

    def generate_entries():
        """Yield candidates in exact default order (generation only)."""
        while heap:
            implausible, rank_sum, _, _, _, stream_id = heapq.heappop(heap)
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
            equivalent_key = (line_index, _canonical_line_key(rendered))
            if equivalent_key in tried_equivalent:
                # Same repair already reached through another mold/fragment
                # (or the original line itself): not an oracle execution and
                # must not consume the candidate budget.
                result["candidates_skipped_equivalent"] += 1
                continue
            tried_equivalent.add(equivalent_key)
            if (filter_context is not None
                    and line_index not in filter_context[1]
                    and _undefined_name_candidate(rendered, filter_context[0])):
                # Provably NameError if executed, baseline if not: not
                # an oracle execution, must not consume the budget.
                result["undefined_name_skipped"] += 1
                continue
            if (arity_context is not None
                    and line_index not in arity_context[2]
                    and _arity_candidate(rendered, arity_context)):
                result["arity_skipped"] += 1
                continue
            entry = {
                "implausible": implausible,
                "kind": stream["kind"],
                "line_index": line_index,
                "rendered": rendered,
                "candidate": candidate,
                "score": float(-(implausible * 1_000_000 + rank_sum)),
            }
            yield entry

    entries = generate_entries()
    if (experimental_kind_round_robin or experimental_min_edit_rerank
            or experimental_line_round_robin or experimental_kind_rr_head10
            or experimental_kind_line_rr_head10
            or experimental_kind_cap_head10
            or experimental_oracle_feedback_rerank
            or experimental_exception_feedback_rerank
            or experimental_crash_demote_rerank
            or experimental_diversity_rerank):
        pool = []
        for entry in entries:
            pool.append(entry)
            if len(pool) >= rerank_pool_size:
                break
        reordered = (_diversity_rerank(pool)
                     if experimental_diversity_rerank
                     else _min_edit_rerank(pool, lines)
                     if experimental_min_edit_rerank
                     else pool[:10] + _kind_round_robin(
                         pool[10:], ("kind", "line_index"))
                     if experimental_kind_line_rr_head10
                     else pool[:10] + _kind_round_robin(pool[10:], "kind")
                     if (experimental_kind_rr_head10
                         or experimental_oracle_feedback_rerank
                         or experimental_exception_feedback_rerank
                     or experimental_crash_demote_rerank)
                     else _kind_round_robin(
                         pool, "line_index" if experimental_line_round_robin
                         else "kind"))
        result["rerank_pool_generated"] = len(pool)
        if (experimental_oracle_feedback_rerank
                or experimental_exception_feedback_rerank
                or experimental_crash_demote_rerank):
            probe, rest = reordered[:15], reordered[15:]
            sink: list = []
            kind = ("exceptions" if (experimental_exception_feedback_rerank
                    or experimental_crash_demote_rerank)
                    else "passed")
            outcome = verify_entries(probe, feedback_sink=sink,
                                     feedback_kind=kind)
            if experimental_crash_demote_rerank:
                result["crash_probe_tried"] = len(sink)
            elif kind == "exceptions":
                result["exception_probe_tried"] = len(sink)
            else:
                result["feedback_probe_tried"] = len(sink)
            if outcome == "exhausted":
                if experimental_crash_demote_rerank:
                    rest, crash_probes, demoted = _crash_demote_rerank(
                        rest, sink)
                    result["crash_probes"] = crash_probes
                    result["crash_demoted"] = demoted
                elif kind == "exceptions":
                    rest, tier, assert_probes, changed = (
                        _exception_feedback_rerank(rest, sink))
                    result["exception_best_tier"] = tier
                    result["exception_assert_probes"] = assert_probes
                    result["exception_reordered"] = changed
                else:
                    rest, best, changed = _feedback_rerank(rest, sink)
                    result["feedback_best_passed"] = best
                    result["feedback_reordered"] = changed
                outcome = verify_entries(rest)
            if outcome == "exhausted":
                outcome = verify_entries(entries)
            if outcome == "budget":
                result["status"] = "budget_exhausted"
            return result
        if experimental_kind_cap_head10:
            capped, deferred = _kind_cap_tail(
                _kind_round_robin(pool[10:], "kind"))
            result["kind_cap_deferred"] = len(deferred)

            def _count_fresh() -> None:
                result["kind_cap_continuation_tried"] += 1

            outcome = verify_entries(pool[:10] + capped)
            if outcome == "exhausted":
                outcome = verify_entries(entries, on_record=_count_fresh)
            if outcome == "exhausted":
                outcome = verify_entries(deferred)
            if outcome == "budget":
                result["status"] = "budget_exhausted"
            return result
        if experimental_oracle_batch:
            # Same re-ranked order + default-order continuation,
            # batched verification (verify_entries); sequential path
            # below is byte-identical to before when batch is off.
            outcome = verify_entries(reordered)
            if outcome == "exhausted":
                outcome = verify_entries(entries)
            if outcome == "budget":
                result["status"] = "budget_exhausted"
            return result
        for entry in reordered:
            if result["candidates_tried"] >= max_candidates:
                result["status"] = "budget_exhausted"
                return result
            if verify_candidate(entry):
                return result
        for entry in entries:
            if result["candidates_tried"] >= max_candidates:
                result["status"] = "budget_exhausted"
                return result
            if verify_candidate(entry):
                return result
        return result
    if experimental_score_band_rerank:
        # Generation only: no oracle budget consumed while pooling.
        rerank_pool = []
        for entry in entries:
            rerank_pool.append(entry)
            if len(rerank_pool) >= rerank_pool_size:
                break
        result["rerank_pool_generated"] = len(rerank_pool)
        outcome = verify_entries(score_band_rerank(
            rerank_pool, lambda e: e["score"],
            depth_cap=rerank_depth_cap, head_cap=rerank_head_cap))
        if outcome != "exhausted":
            if outcome == "budget":
                result["status"] = "budget_exhausted"
            return result
        # Continuation: pool exhausted without a verified candidate and
        # budget remains -- resume generating/verifying in default order
        # instead of truncating the search at the pool (the pre-continuation
        # component lost every candidate beyond rerank_pool_size).
        def _count_continuation() -> None:
            result["rerank_continuation_tried"] += 1

        outcome = verify_entries(entries, on_record=_count_continuation)
        if outcome == "budget":
            result["status"] = "budget_exhausted"
        return result
    if (experimental_off_by_one_late_slot or experimental_not_toggle_late_slot
            or experimental_antonym_late_slot
            or experimental_sign_toggle_late_slot
            or experimental_index_toggle_late_slot
            or experimental_sorted_toggle_late_slot
            or experimental_ternary_swap_late_slot
            or experimental_len_toggle_late_slot
            or experimental_abs_toggle_late_slot
            or experimental_round_toggle_late_slot
            or experimental_strip_toggle_late_slot):
        # Late specs never entered the heap: positions <=40 are exactly
        # default. Odd positions >40 spend them (plausible, localized
        # lines first); dedup/syntax checks mirror generate_entries.
        late_specs.sort(key=lambda spec: (
            1 if (_type_implausible(spec["rendered"])
                  or _degenerate(spec["rendered"])) else 0,
            spec["localization_penalty"], spec["priority"],
            spec["line_index"]))

        def next_late() -> dict[str, Any] | None:
            while late_specs:
                spec = late_specs.pop(0)
                candidate_line = spec["indent"] + spec["rendered"] + "\n"
                if candidate_line == spec["line"]:
                    continue
                candidate = "".join(
                    lines[:spec["line_index"]] + [candidate_line]
                    + lines[spec["line_index"] + 1:])
                if candidate in tried_sources:
                    continue
                tried_sources.add(candidate)
                try:
                    ast.parse(candidate)
                except SyntaxError:
                    result["candidates_skipped_invalid"] += 1
                    continue
                key = (spec["line_index"],
                       _canonical_line_key(spec["rendered"]))
                if key in tried_equivalent:
                    result["candidates_skipped_equivalent"] += 1
                    continue
                tried_equivalent.add(key)
                implausible = 1 if (_type_implausible(spec["rendered"])
                                    or _degenerate(spec["rendered"])) else 0
                return {"implausible": implausible, "kind": spec["kind"],
                        "line_index": spec["line_index"],
                        "rendered": spec["rendered"], "candidate": candidate,
                        "score": float(-(implausible * 1_000_000 + _OFF_BY_ONE_RANK
                                         + spec["localization_penalty"]))}
            return None

        while result["candidates_tried"] < max_candidates:
            position = result["candidates_tried"] + 1
            entry = next_late() if position > 40 and position % 2 == 1 else None
            if entry is None:
                entry = next(entries, None)
            if entry is None and position > 40:
                entry = next_late()
            if entry is None:
                break
            if verify_candidate(entry):
                return result
        if result["candidates_tried"] >= max_candidates:
            result["status"] = "budget_exhausted"
        return result
    outcome = verify_entries(entries)
    if outcome == "budget":
        result["status"] = "budget_exhausted"
    return result

def candidate_rerank_record(result: dict[str, Any], pool: str) -> dict[str, Any]:
    """Convert a search result's candidate_records to the exact record
    shape research/offline-verifier-rerank/evaluate.py consumes
    ({pool, correct, scores, cost}); top_k for evaluate() is
    len(correct), so only equal-length prefixes are comparable there.
    Generator scores make re-ranking the identity (gain 0 baseline);
    a verifier experiment substitutes its own scores and measured
    per-candidate cost. Malformed/absent records reject, never default.
    """
    records = result.get("candidate_records") if isinstance(result, dict) else None
    if not isinstance(pool, str) or not pool.strip():
        raise ValueError("pool must be a non-empty string")
    if not isinstance(records, list) or len(records) < 2:
        raise ValueError("candidate_records must hold at least 2 candidates")
    correct: list[bool] = []
    scores: list[float] = []
    costs: list[float] = []
    for record in records:
        if not isinstance(record, dict) or not {"score", "correct", "cost"} <= record.keys():
            raise ValueError("candidate record must carry score/correct/cost")
        score, label, cost = record["score"], record["correct"], record["cost"]
        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(score)
            or not isinstance(label, bool)
            or isinstance(cost, bool)
            or not isinstance(cost, (int, float))
            or not math.isfinite(cost)
            or cost < 0
        ):
            raise ValueError("candidate score/cost finite, correct boolean")
        correct.append(label)
        scores.append(float(score))
        costs.append(float(cost))
    return {"pool": pool.strip(), "correct": correct, "scores": scores, "cost": max(costs)}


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
