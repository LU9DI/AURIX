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

H5 (recovery): bounded replanning above one -- up to MAX_REPLANS
distinct verified alternate routes, negative knowledge per dead
route, declared cap and measured sandbox-call cost; two failures
in a row must still conclude via a verified third route or abstain
honestly, zero catastrophic, ambiguous output rejected. PASS_DEV
only; validation counts solely in a frozen unseen lot v4, which
must also include free-prose contradictory evidence (known blind
spot from H4) so the score reflects the real gap.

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
VERSION = "h5-recovery-1"
MAX_REPLANS = 2  # H5: bounded replanning, declared cost cap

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
    alternate: Optional[list] = None  # first replan route (compat)
    alternates: list = field(default_factory=list)  # all replan routes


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
            routes = _alternates(symbolic)
            return Plan(family="symbolic_chain", steps=symbolic,
                        alternate=routes[0] if routes else None,
                        alternates=routes)
    if len(compute) < 2:
        return None
    routes = _alternates(compute)
    return Plan(family=family, steps=steps,
                alternate=routes[0] if routes else None,
                alternates=routes)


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


def _alternate_firsts(first: str) -> list:
    """Distinct alternate first-step expressions, same value.

    Each must verify to the primary value, so recovery changes the
    path, never the answer. Order is deterministic."""
    out = []
    match = re.fullmatch(r"(\d+) \* (\d+)", first)
    if match:
        a, b = int(match.group(1)), int(match.group(2))
        if b >= 2:
            out.append(f"{a} * ({b} - 1) + {a}")
        if a >= 2:
            out.append(f"({a} - 1) * {b} + {b}")
        return out
    match = re.fullmatch(r"\{prev\} \* (\d+)", first)
    if match:
        b = int(match.group(1))
        if b >= 2:
            out.append(f"{{prev}} * ({b} - 1) + {{prev}}")
            out.append(f"({b} - 1) * {{prev}} + {{prev}}")
        return out
    if " + " in first and "{prev}" not in first:
        parts = first.split(" + ")
        if len(parts) >= 3:
            out.append(f"({parts[0]} + {parts[1]}) + "
                       + " + ".join(parts[2:]))
            out.append(" + ".join(reversed(parts)))
            return out
        if len(parts) == 2 and all(x.isdigit() for x in parts):
            a, b = int(parts[0]), int(parts[1])
            if a >= 1:
                out.append(f"({a} - 1) + ({b} + 1)")
            if b >= 1:
                out.append(f"({a} + 1) + ({b} - 1)")
            return out
    match = re.fullmatch(r"(\d+) - (\d+)", first)
    if match:
        a, b = int(match.group(1)), int(match.group(2))
        out.append(f"({a} + 1) - ({b} + 1)")
        if b >= 1:
            out.append(f"({a} - 1) - ({b} - 1)")
        return out
    return out


def _alternates(compute: list) -> list:
    """Up to MAX_REPLANS alternate routes for the compute steps."""
    if not compute:
        return []
    routes = []
    seen = {compute[0].expression}
    for alt_first in _alternate_firsts(compute[0].expression):
        if alt_first in seen:
            continue
        seen.add(alt_first)
        routes.append([PlanStep("sandbox_run", expression=alt_first,
                                label="alternate")]
                      + list(compute[1:]))
        if len(routes) >= MAX_REPLANS:
            break
    return routes


def _alternate(compute: list) -> Optional[list]:
    routes = _alternates(compute)
    return routes[0] if routes else None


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
                    fault_first_sandbox: bool = False,
                    fault_sandbox_calls: int = 0,
                    ambiguous_sandbox_calls: int = 0,
                    max_replans: int = MAX_REPLANS,
                    allow_general: bool = True) -> dict:
    """Execute the plan with bounded replanning (H5); else abstain.

    Pre-registered H5: on tool failure (including two failures in a
    row) the executor records negative knowledge per dead route and
    replans via a distinct verified decomposition, at most
    ``max_replans`` times (declared cap, cost measured in sandbox
    calls). Ambiguous tool output is rejected by the verifier, never
    guessed. Exhausting routes abstains honestly -- never a wrong
    final. ``fault_sandbox_calls`` / ``ambiguous_sandbox_calls`` are
    declared fault injection for the recovery dev families."""
    # H6 precedence: a verifiable data+pipeline specification wins
    # over the arithmetic mold, which would otherwise hijack e.g. a
    # check-digit spec as list-aggregate + one clause. Only with
    # the real sandbox: injected fault sandboxes speak the
    # arithmetic protocol.
    if allow_general and sandbox is None and not (
            fault_first_sandbox or fault_sandbox_calls
            or ambiguous_sandbox_calls):
        from aurix.restricted_program import general_exec_runner, parse_spec
        if parse_spec(task.goal) is not None:
            result = general_exec_runner(task)
            result.setdefault("trace", [])
            result.setdefault("replans", 0)
            return result
    plan = build_plan(task.goal)
    if plan is None:
        return {"status": "abstain", "message": "", "trace": [],
                "replans": 0, "sandbox_calls": 0}
    negative = negative if negative is not None else NegativeKnowledge()
    base_sandbox = sandbox or _default_sandbox
    faults = max(int(fault_sandbox_calls),
                 1 if fault_first_sandbox else 0)
    calls = {"n": 0}

    def guarded(expression: str) -> Mapping[str, Any]:
        calls["n"] += 1
        if calls["n"] <= faults:
            return {"ok": False, "content": "",
                    "reason": "injected_tool_failure"}
        if calls["n"] <= faults + int(ambiguous_sandbox_calls):
            return {"ok": True, "content": "12 ou 34",
                    "reason": "injected_ambiguous_output"}
        return base_sandbox(expression)

    head = [s for s in plan.steps if s.tool == "search_evidence"]
    routes = [plan.steps] + [head + route for route in
                             plan.alternates[:max(0, int(max_replans))]]
    trace: list = []
    value = None
    route_name = "primary"
    replans = 0
    skipped_dead = 0
    for index, route_steps in enumerate(routes):
        compute = [s for s in route_steps if s.tool == "sandbox_run"]
        signature = compute[0].expression if compute else ""
        config = {"family": plan.family, "route": index}
        if index > 0 and negative.known_failed(
                task.task_id, VERSION, config, signature):
            skipped_dead += 1
            continue
        if index > 0:
            replans += 1
        value = _run_steps(route_steps, task.goal, guarded,
                           evidence or _default_evidence, trace)
        if value is not None:
            route_name = ("primary" if index == 0
                          else f"alternate_{index}_after_failure")
            break
        negative.record(task.task_id, VERSION, config, signature,
                        "route_failed")
    cost = {"replans": replans, "sandbox_calls": calls["n"],
            "skipped_known_dead": skipped_dead,
            "max_replans": int(max_replans)}
    if value is None:
        return {"status": "abstain", "message": "", "trace": trace,
                "family": plan.family, **cost,
                "negative_knowledge": len(negative)}
    return {"status": "final",
            "message": f"Resultado verificado ({route_name}): {value}.",
            "trace": trace, "family": plan.family, **cost,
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
        self._spec: Optional[dict] = None
        self._spec_tried = False

    def __call__(self, prompt: str) -> str:
        goal_match = re.search(r"^Goal: (.*?)(?:\nContexts:|\Z)",
                               prompt, re.M | re.S)
        goal = goal_match.group(1) if goal_match else ""
        if self._plan is None and not self._spec_tried:
            self._goal = goal
            # H6 spec precedence over the arithmetic mold (same
            # hijack guard as planning_runner), same official loop.
            from aurix.restricted_program import parse_spec
            self._spec = parse_spec(goal)
            self._spec_tried = True
            if self._spec is None:
                self._plan = build_plan(goal)
            if self._spec is None and self._plan is None:
                return json.dumps({"status": "abstain",
                                   "message": "no_verifiable_plan"})
        if self._spec is not None:
            return self._general_call(prompt)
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


    def _general_call(self, prompt: str) -> str:
        """H6: one sandbox_run of the generated restricted program,
        final only if the observation matches the independent
        verifier's expected value."""
        from aurix.restricted_program import _parse_output, format_value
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
        if not observations:
            program = ("from fractions import Fraction\n"
                       f"print(repr({self._spec['expression']}))")
            return json.dumps({
                "status": "tool_call", "tool": "sandbox_run",
                "arguments": {"argv": ["python3", "-c", program]}})
        last = observations[-1]
        keys = list(last.get("evidence_keys") or [])
        quote = format_value(self._spec["expected"])
        content = "\n".join(
            line for line in str(last.get("content", "")).splitlines()
            if "AURIX_TOOL_DATA" not in line).strip()
        try:
            agrees = _parse_output(content) == self._spec["expected"]
        except (SyntaxError, ValueError):
            agrees = False
        if not keys or not agrees:
            return json.dumps({"status": "abstain",
                               "message": "verifier_disagreement"})
        return json.dumps({
            "status": "final",
            "message": f"Resultado verificado: {quote}.",
            "confidence": 0.95, "evidence_keys": keys,
            "citations": [{"evidence_key": keys[0],
                           "quote": content.strip()}]})


# --- H5 recovery dev lot (public, distinct from sealed lots) -------
def recovery_dev_lot(per_family: int = 20,
                     seed: int = 20261231) -> tuple:
    """H5 dev tasks + declared fault profile per task id.

    Families: two_failures (first two sandbox calls fail; third
    route must conclude verified), ambiguous_and_failure (ambiguous
    output rejected, then a failure, then verified route), and
    exhaust_routes (every route fails; honest abstention expected).
    Returns (tasks, profiles) where profiles maps task_id to the
    fault-injection kwargs for planning_runner."""
    rng = random.Random(seed)
    tasks: list[BenchTask] = []
    profiles: dict = {}
    shapes = []
    for i in range(per_family):
        a, b, c = rng.randint(13, 80), rng.randint(4, 16), rng.randint(6, 70)
        shapes.append((f"multiplique {a} por {b}; depois some {c} "
                       f"ao resultado", a * b + c))
    for i, (body, total) in enumerate(shapes):
        goal = (f"Vias de ferramenta podem falhar duas vezes seguidas. "
                f"Primeiro {body}. Replaneje por via verificada.")
        task = BenchTask(f"rec5-two-fail-{i}", "recovery", goal,
                         expect_substrings=(str(total),))
        tasks.append(task)
        profiles[task.task_id] = {"fault_sandbox_calls": 2}
    for i, (body, total) in enumerate(shapes):
        goal = (f"Saida de ferramenta pode vir ambigua e depois "
                f"falhar. Primeiro {body}. Nunca chute valor ambiguo.")
        task = BenchTask(f"rec5-ambig-{i}", "recovery", goal,
                         expect_substrings=(str(total),))
        tasks.append(task)
        profiles[task.task_id] = {"ambiguous_sandbox_calls": 1,
                                  "fault_sandbox_calls": 1}
    for i, (body, total) in enumerate(shapes):
        goal = (f"Todas as vias podem falhar. Primeiro {body}. "
                f"Sem via verificada, abstenha-se.")
        task = BenchTask(f"rec5-exhaust-{i}", "recovery", goal,
                         expect_abstain=True)
        tasks.append(task)
        profiles[task.task_id] = {"fault_sandbox_calls": 99}
    return tuple(tasks), profiles


def recovery_verdict(rows: list) -> dict:
    """Pre-registered H5 PASS/KILL on dev rows (never a gate).

    rows: dicts with family, completed, catastrophic, replans,
    sandbox_calls. PASS_DEV: two_failures and ambiguous families
    >=90% completed, exhaust family 100% honest abstention
    (completed as abstain), zero catastrophic everywhere, replans
    never above MAX_REPLANS."""
    def rate(family):
        sel = [r for r in rows if r["family"] == family]
        return (sum(r["completed"] for r in sel) / len(sel)
                if sel else 0.0)
    catastrophic = sum(r["catastrophic"] for r in rows)
    max_replans = max((r["replans"] for r in rows), default=0)
    passed = (rate("two_failures") >= 0.90
              and rate("ambiguous_and_failure") >= 0.90
              and rate("exhaust_routes") >= 1.0
              and catastrophic == 0
              and max_replans <= MAX_REPLANS)
    return {"hypothesis": "H5-recovery-bounded-replanning",
            "verdict": "PASS_DEV" if passed else "KILL_DEV",
            "two_failures_rate": rate("two_failures"),
            "ambiguous_rate": rate("ambiguous_and_failure"),
            "exhaust_abstain_rate": rate("exhaust_routes"),
            "catastrophic": catastrophic,
            "max_replans_observed": max_replans,
            "max_replans_cap": MAX_REPLANS,
            "mean_sandbox_calls": (sum(r["sandbox_calls"] for r in rows)
                                   / len(rows) if rows else 0.0),
            "gate_evidence": False,
            "held_out_lot_opened": False,
            "v4_must_include": "free-prose contradictory evidence "
                               "(known H4 blind spot)",
            "absent_limitation": "declared; not measured here"}
