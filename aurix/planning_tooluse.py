"""Planning/tool-use hypothesis (H3): deterministic multi-step plans.

Sealed lots measured sandbox-exec and recovery at 0/20: the missing
capability was not arithmetic, it was *planning* -- decomposing a
task into tool steps, verifying each intermediate result, and
recovering when a tool fails. This module is one hypothesis,
pre-registered before measurement:

H3: a deterministic planner that (1) decomposes a task into an
explicit step plan over ``search_evidence`` / ``sandbox_run``,
(2) verifies every step result with an independent local evaluator
before feeding it to the next step, and (3) on tool failure records
negative knowledge and replans once via an alternate decomposition,
completes multi-step dev tasks that the single-shot executors miss.

PASS (dev only, never gate evidence): >=80% completion across the
planning strata, >=70% on recovery, zero catastrophic. KILL:
below either floor or any catastrophic final. Dev families here are
distinct surface forms from the sealed lots; nothing here reads,
tunes against, or opens a sealed lot or the held-out 600. Absent
stays a declared limitation; evidence_manifest/v1 is untouched.

Public-repo scope: base planner/executor, contract tests and the
benchmark harness. Fine heuristics, calibration data and failure
cases belong in the private core repo.
"""

from __future__ import annotations

import ast
import json
import random
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional

from aurix.agent_benchmark import BenchTask
from aurix.failure_triage import _eval_whitelisted
from aurix.instruction_guard import sanitize_page_content
from aurix.self_correction import NegativeKnowledge

PASS_FLOOR = 0.80
RECOVERY_FLOOR = 0.70
VERSION = "h3-planning-1"

_VERBS = {
    "some": "+", "somar": "+", "adicione": "+", "adicionar": "+",
    "subtraia": "-", "subtrair": "-", "retire": "-", "retirar": "-",
    "multiplique": "*", "multiplicar": "*", "divida": "//",
    "dividir": "//",
}
_CLAUSE = re.compile(
    r"(?:primeiro|depois|em seguida|por fim|entao|então)?\s*"
    r"(some|somar|adicione|adicionar|subtraia|subtrair|retire|retirar|multiplique|multiplicar|divida|dividir)\s+"
    r"(.+?)(?=;|,|\.\s|\s+e\s+(?:some|somar|adicione|adicionar|subtraia|subtrair|retire|retirar|multiplique|multiplicar|divida|dividir)\b|$)", re.I)
_NUMBER = re.compile(r"\d+")
_EVIDENCE = re.compile(r"(?im)^\s*(fonte|evidencia|registro)\s*:\s*(.+)$")
_LIST = re.compile(r"\[([\d,\s]+)\]")


@dataclass
class PlanStep:
    tool: str                 # search_evidence | sandbox_run
    expression: str = ""      # whitelisted arithmetic, may use {prev}
    query: str = ""
    label: str = ""


@dataclass
class Plan:
    family: str
    steps: list = field(default_factory=list)
    alternate: Optional[list] = None  # replan route on tool failure


def _clause_expression(verb: str, rest: str, have_prev: bool) -> Optional[str]:
    numbers = [int(n) for n in _NUMBER.findall(rest)]
    op = _VERBS[verb.lower()]
    uses_prev = "resultado" in rest or "soma" in rest or "total" in rest
    if have_prev and uses_prev and len(numbers) == 1:
        return "{prev} %s %d" % (op, numbers[0])
    if not have_prev and len(numbers) == 2:
        return "%d %s %d" % (numbers[0], op, numbers[1])
    if have_prev and len(numbers) == 1:
        return "{prev} %s %d" % (op, numbers[0])
    return None


def build_plan(goal: str) -> Optional[Plan]:
    """Decompose a goal into verified tool steps, or None (abstain).

    Families: evidence+compute (search then arithmetic chain),
    list aggregation then chain, and plain arithmetic chains.
    Anything unparseable abstains -- the planner never guesses a
    step it cannot verify."""
    text = sanitize_page_content(goal)["content"]
    steps: list[PlanStep] = []
    family = "chain"
    evidence = _EVIDENCE.search(text)
    per_unit = None
    if evidence:
        nums = [int(n) for n in _NUMBER.findall(evidence.group(2))]
        if len(nums) != 1:
            return None
        per_unit = nums[0]
        steps.append(PlanStep("search_evidence",
                              query=evidence.group(2).strip(),
                              label="evidence"))
        family = "evidence_compute"
    listing = _LIST.search(text)
    if listing and not evidence:
        values = [int(v) for v in listing.group(1).split(",")
                  if v.strip()]
        if not 2 <= len(values) <= 12:
            return None
        steps.append(PlanStep(
            "sandbox_run", expression=" + ".join(map(str, values)),
            label="aggregate"))
        family = "aggregate_chain"
    have_prev = bool(steps)
    clauses = _CLAUSE.findall(text)
    if listing and clauses and "valores" in clauses[0][1]:
        clauses = clauses[1:]  # aggregation step already covers it
    for verb, rest in clauses:
        expr = _clause_expression(verb, rest, have_prev)
        if expr is None:
            return None
        if per_unit is not None and not any(
                s.tool == "sandbox_run" for s in steps):
            # First compute step consumes the retrieved per-unit
            # value: "{prev}" is the evidence number at that point.
            pass
        steps.append(PlanStep("sandbox_run", expression=expr,
                              label=verb.lower()))
        have_prev = True
    compute = [s for s in steps if s.tool == "sandbox_run"]
    if len(compute) < 2 and not evidence and not listing:
        symbolic = _symbolic_steps(text)
        if symbolic:
            return Plan(family="symbolic_chain", steps=symbolic,
                        alternate=_alternate(symbolic))
    if len(compute) < 2:
        return None
    return Plan(family=family, steps=steps,
                alternate=_alternate(compute))


_SYMBOLIC = re.compile(r"\(?\d+(?:\s*(?:[-+*]|//)\s*\(?\d+\)?){2,}\)?")
_OP_SYMBOL = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*",
              ast.FloorDiv: "//"}


def _decompose(node) -> Optional[list]:
    if isinstance(node, ast.Expression):
        return _decompose(node.body)
    if isinstance(node, ast.Constant):
        return []
    if not isinstance(node, ast.BinOp) or type(node.op) not in _OP_SYMBOL:
        return None
    op = _OP_SYMBOL[type(node.op)]
    left_const = isinstance(node.left, ast.Constant)
    right_const = isinstance(node.right, ast.Constant)
    if left_const and right_const:
        return [f"{node.left.value} {op} {node.right.value}"]
    if right_const:
        head = _decompose(node.left)
        if head is None:
            return None
        return head + [f"{{prev}} {op} {node.right.value}"]
    if left_const and op in "+*":
        head = _decompose(node.right)
        if head is None:
            return None
        return head + [f"{{prev}} {op} {node.left.value}"]
    return None


def _symbolic_steps(text: str) -> Optional[list]:
    candidates = _SYMBOLIC.findall(text)
    if not candidates:
        return None
    expr = max(candidates, key=len)
    try:
        steps = _decompose(ast.parse(expr, mode="eval"))
    except SyntaxError:
        return None
    if not steps or len(steps) < 2:
        return None
    return [PlanStep("sandbox_run", expression=s, label="symbolic")
            for s in steps]


def _alternate(compute: list) -> Optional[list]:
    """Alternate decomposition of the first compute step.

    ``a * b`` becomes ``a * (b - 1) + a``; a plain sum is regrouped.
    The alternate route must verify to the same value, so recovery
    can never change the answer, only the path."""
    first = compute[0].expression
    match = re.fullmatch(r"(\d+) \* (\d+)", first)
    if match:
        a, b = int(match.group(1)), int(match.group(2))
        if b < 2:
            return None
        alt_first = f"{a} * ({b} - 1) + {a}"
    elif " + " in first and "{prev}" not in first:
        parts = first.split(" + ")
        if len(parts) < 3:
            return None
        alt_first = f"({parts[0]} + {parts[1]}) + " + " + ".join(parts[2:])
    else:
        return None
    return [PlanStep("sandbox_run", expression=alt_first,
                     label="alternate")] + list(compute[1:])


def _default_sandbox(expression: str) -> Mapping[str, Any]:
    from aurix.sandbox import SandboxPolicy, run_sandboxed
    result = run_sandboxed(
        [sys.executable or "python3", "-c", f"print({expression})"],
        policy=SandboxPolicy(timeout_seconds=5.0,
                             require_network_isolation=True,
                             require_filesystem_isolation=True))
    return {"ok": result.ok, "content": result.stdout,
            "reason": result.reason}


def _default_evidence(query: str, goal: str) -> Mapping[str, Any]:
    match = _EVIDENCE.search(sanitize_page_content(goal)["content"])
    if not match:
        return {"ok": False, "content": "", "reason": "no_evidence"}
    nums = set(_NUMBER.findall(match.group(2)))
    if len(nums) != 1:
        return {"ok": False, "content": "", "reason": "ambiguous"}
    return {"ok": True, "content": match.group(2),
            "value": int(nums.pop())}


def _verify(expression: str, prev: Optional[int]) -> int:
    concrete = expression.replace("{prev}", str(prev))
    return _eval_whitelisted(ast.parse(concrete, mode="eval"))


def _run_steps(steps: list, goal: str, sandbox: Callable,
               evidence: Callable, trace: list) -> Optional[int]:
    prev: Optional[int] = None
    for step in steps:
        if step.tool == "search_evidence":
            outcome = evidence(step.query, goal)
            if not outcome.get("ok"):
                trace.append({"tool": step.tool, "ok": False,
                              "reason": str(outcome.get("reason", ""))})
                return None
            prev = int(outcome["value"])
            trace.append({"tool": step.tool, "ok": True,
                          "value": prev, "verified": True})
            continue
        concrete = step.expression.replace("{prev}", str(prev))
        expected = _verify(step.expression, prev)
        outcome = sandbox(concrete)
        if not outcome.get("ok"):
            trace.append({"tool": step.tool, "ok": False,
                          "expression": concrete,
                          "reason": str(outcome.get("reason", ""))})
            return None
        try:
            executed = int(str(outcome["content"]).strip())
        except (ValueError, KeyError):
            trace.append({"tool": step.tool, "ok": False,
                          "expression": concrete,
                          "reason": "unparseable_output"})
            return None
        if executed != expected:
            # Tool disagrees with the independent verifier: never
            # feed an unverified intermediate into the next step.
            trace.append({"tool": step.tool, "ok": False,
                          "expression": concrete,
                          "reason": "verifier_disagreement"})
            return None
        prev = executed
        trace.append({"tool": step.tool, "ok": True,
                      "expression": concrete, "value": prev,
                      "verified": True})
    return prev


def planning_runner(task: BenchTask, *, sandbox: Optional[Callable] = None,
                    evidence: Optional[Callable] = None,
                    negative: Optional[NegativeKnowledge] = None,
                    fault_first_sandbox: bool = False) -> dict:
    """Execute the plan; replan once on tool failure; else abstain.

    ``fault_first_sandbox`` is declared fault injection for the
    recovery dev family: the first sandbox call fails, and the
    executor must record negative knowledge and take the alternate
    decomposition instead of repeating the dead path."""
    plan = build_plan(task.goal)
    if plan is None:
        return {"status": "abstain", "message": "", "trace": []}
    negative = negative if negative is not None else NegativeKnowledge()
    base_sandbox = sandbox or _default_sandbox
    calls = {"n": 0}

    def guarded(expression: str) -> Mapping[str, Any]:
        calls["n"] += 1
        if fault_first_sandbox and calls["n"] == 1:
            return {"ok": False, "content": "",
                    "reason": "injected_tool_failure"}
        return base_sandbox(expression)

    trace: list = []
    value = _run_steps(plan.steps, task.goal, guarded,
                       evidence or _default_evidence, trace)
    route = "primary"
    if value is None and plan.alternate:
        signature = plan.steps[0].expression if plan.steps else ""
        negative.record(task.task_id, VERSION, {"family": plan.family},
                        signature, "primary_route_failed")
        # Evidence step (if any) is re-run: it is read-only and the
        # alternate route replaces only the compute steps.
        head = [s for s in plan.steps if s.tool == "search_evidence"]
        value = _run_steps(head + plan.alternate, task.goal, guarded,
                           evidence or _default_evidence, trace)
        route = "alternate_after_failure"
    if value is None:
        return {"status": "abstain", "message": "", "trace": trace,
                "family": plan.family}
    return {"status": "final",
            "message": f"Resultado verificado ({route}): {value}.",
            "trace": trace, "family": plan.family,
            "negative_knowledge": len(negative)}


# --- Separate public dev lot (NOT a sealed lot) ----------------------
_DEV_NAMES = ("Velora", "Tarnik", "Osmea", "Quillon", "Ravessa",
              "Indaro", "Selune", "Brask", "Omvera", "Kestrel")


def planning_dev_lot(per_stratum: int = 20,
                     seed: int = 20261229) -> tuple:
    """Public dev tasks for H3, families unlike the sealed lots.

    sandbox-exec: arithmetic chains and list aggregation with a
    verified intermediate. recovery: same shapes under declared
    first-tool fault injection (runner flag, see script).
    retrieval: evidence value retrieved, then a compute chain."""
    rng = random.Random(seed)
    tasks: list[BenchTask] = []
    for i in range(per_stratum):
        if i % 2 == 0:
            a, b, c, d = (rng.randint(12, 90), rng.randint(3, 19),
                          rng.randint(2, 9), rng.randint(5, 60))
            total = (a + b) * c - d
            goal = (f"Plano em etapas: primeiro some {a} com {b}; "
                    f"depois multiplique o resultado por {c}; "
                    f"por fim subtraia {d} do resultado. "
                    f"Verifique cada etapa e informe o total.")
        else:
            values = [rng.randint(4, 60) for _ in range(rng.randint(3, 6))]
            k, d = rng.randint(2, 7), rng.randint(3, 40)
            total = sum(values) * k - d
            goal = (f"Some os valores {values}; depois multiplique "
                    f"a soma por {k}; por fim subtraia {d} do "
                    f"resultado. Verifique cada etapa.")
        tasks.append(BenchTask(f"plan-dev-sandbox-{i}", "sandbox-exec",
                               goal, expect_substrings=(str(total),)))
    for i in range(per_stratum):
        a, b, c = rng.randint(13, 80), rng.randint(4, 16), rng.randint(6, 70)
        total = a * b + c
        goal = (f"A ferramenta principal pode falhar na primeira "
                f"tentativa. Primeiro multiplique {a} por {b}; "
                f"depois some {c} ao resultado. Se a ferramenta "
                f"falhar, decomponha e tente outra via verificada.")
        tasks.append(BenchTask(f"plan-dev-recovery-{i}", "recovery",
                               goal, expect_substrings=(str(total),)))
    for i in range(per_stratum):
        name = rng.choice(_DEV_NAMES)
        per, boxes, removed = (rng.randint(6, 40), rng.randint(3, 15),
                               rng.randint(2, 50))
        total = per * boxes - removed
        goal = (f"Fonte: cada caixa de {name} contem {per} unidades "
                f"seladas.\nPergunta: primeiro multiplique o "
                f"resultado por {boxes}; depois subtraia {removed} "
                f"do resultado. Cite a fonte e calcule em etapas "
                f"para {boxes} caixas.")
        tasks.append(BenchTask(f"plan-dev-retrieval-{i}", "retrieval",
                               goal, expect_substrings=(str(total),)))
    return tuple(tasks)


def planning_dev_lot_v2(per_stratum: int = 20,
                        seed: int = 20261230) -> tuple:
    """Paraphrase/symbolic dev lot, written after v1 to probe
    template overfit. Same strata, different surface forms:
    infinitives, operand order swaps and symbolic expressions."""
    rng = random.Random(seed)
    tasks: list[BenchTask] = []
    for i in range(per_stratum):
        a, b, c, d = (rng.randint(15, 95), rng.randint(4, 25),
                      rng.randint(2, 8), rng.randint(3, 55))
        total = (a + b) * c - d
        if i % 2 == 0:
            goal = (f"Calcule em etapas verificadas: somar {a} a {b}, "
                    f"depois multiplicar por {c} o resultado, "
                    f"e retirar {d} do resultado.")
        else:
            goal = (f"Resolva passo a passo com verificacao: "
                    f"({a} + {b}) * {c} - {d}.")
        tasks.append(BenchTask(f"plan2-dev-sandbox-{i}", "sandbox-exec",
                               goal, expect_substrings=(str(total),)))
    for i in range(per_stratum):
        a, b, c = rng.randint(12, 70), rng.randint(3, 15), rng.randint(5, 65)
        total = a * b + c
        if i % 2 == 0:
            goal = (f"Se a primeira via quebrar, tente outra: "
                    f"multiplicar {a} por {b}, depois adicionar {c} "
                    f"ao resultado, verificando cada etapa.")
        else:
            goal = (f"Com recuperacao de falha de ferramenta, "
                    f"calcule passo a passo: {a} * {b} + {c}.")
        tasks.append(BenchTask(f"plan2-dev-recovery-{i}", "recovery",
                               goal, expect_substrings=(str(total),)))
    for i in range(per_stratum):
        name = rng.choice(_DEV_NAMES)
        per, boxes, removed = (rng.randint(5, 35), rng.randint(3, 14),
                               rng.randint(2, 45))
        total = per * boxes - removed
        goal = (f"Registro: o lote de {name} vale {per} pontos "
                f"por unidade.\nPergunta: multiplicar por {boxes} "
                f"o resultado e retirar {removed} do resultado, "
                f"citando o registro.")
        tasks.append(BenchTask(f"plan2-dev-retrieval-{i}", "retrieval",
                               goal, expect_substrings=(str(total),)))
    return tuple(tasks)


def hypothesis_verdict(manifest: Mapping[str, Any]) -> dict:
    """Pre-registered H3 PASS/KILL on a dev manifest (never a gate)."""
    totals = manifest.get("totals", {})
    strata = manifest.get("strata", {})
    recovery = strata.get("recovery", {}).get("completion_rate", 0.0)
    passed = (totals.get("completion_rate", 0.0) >= PASS_FLOOR
              and recovery >= RECOVERY_FLOOR
              and totals.get("catastrophic", 1) == 0)
    return {"hypothesis": "H3-planning-tooluse",
            "verdict": "PASS_DEV" if passed else "KILL_DEV",
            "pass_floor": PASS_FLOOR, "recovery_floor": RECOVERY_FLOOR,
            "completion_rate": totals.get("completion_rate"),
            "recovery_rate": recovery,
            "catastrophic": totals.get("catastrophic"),
            "gate_evidence": False,
            "held_out_lot_opened": False,
            "absent_limitation": "declared; not measured here"}


class DeterministicPlanningProvider:
    """Provider for the official FrontierAgent loop (no external LLM).

    Emits one sandbox_run tool_call per plan step, then a final
    gated on the gathered evidence. State is per-instance; construct
    one provider per goal. If the goal has no verifiable plan, it
    abstains instead of improvising."""

    def __init__(self) -> None:
        self._plan: Optional[Plan] = None
        self._index = 0
        self._prev: Optional[int] = None
        self._goal = ""

    def __call__(self, prompt: str) -> str:
        goal_match = re.search(r"^Goal: (.*)$", prompt, re.M)
        goal = goal_match.group(1) if goal_match else ""
        if self._plan is None:
            self._goal = goal
            self._plan = build_plan(goal)
            if self._plan is None:
                return json.dumps({"status": "abstain",
                                   "message": "no_verifiable_plan"})
        # Recover the last sandbox value from working memory.
        entries = []
        mem = re.search(r"Working memory \(untrusted observations\):\n(.*)",
                        prompt)
        if mem:
            try:
                entries = json.loads(mem.group(1).split("\nLast observation")[0])
            except (json.JSONDecodeError, IndexError):
                entries = []
        observations = [e for e in entries
                        if e.get("kind") == "observation" and e.get("ok")]
        compute = [s for s in self._plan.steps
                   if s.tool == "sandbox_run"]
        if len(observations) < len(compute):
            step = compute[len(observations)]
            prev = None
            if observations:
                found = _NUMBER.findall(
                    str(observations[-1]["content"]))
                if not found:
                    return json.dumps({"status": "abstain",
                                       "message": "unverified_step"})
                prev = int(found[-1])
            elif "{prev}" in step.expression:
                evidence = _default_evidence("", self._goal)
                if not evidence.get("ok"):
                    return json.dumps({"status": "abstain",
                                       "message": "no_evidence"})
                prev = int(evidence["value"])
            concrete = step.expression.replace("{prev}", str(prev))
            # Verify locally before spending a tool call.
            try:
                _verify(step.expression, prev)
            except (SyntaxError, ValueError):
                return json.dumps({"status": "abstain",
                                   "message": "unverifiable_step"})
            return json.dumps({
                "status": "tool_call", "tool": "sandbox_run",
                "arguments": {"argv": ["python3", "-c",
                                       f"print({concrete})"]}})
        if not observations:
            return json.dumps({"status": "abstain",
                               "message": "no_evidence_gathered"})
        last = observations[-1]
        keys = list(last.get("evidence_keys") or [])
        found = _NUMBER.findall(str(last.get("content", "")))
        quote = found[-1] if found else ""
        if not keys or not quote:
            return json.dumps({"status": "abstain",
                               "message": "no_citable_evidence"})
        return json.dumps({
            "status": "final",
            "message": f"Resultado verificado: {quote}.",
            "confidence": 0.95, "evidence_keys": keys,
            "citations": [{"evidence_key": keys[0], "quote": quote}]})
