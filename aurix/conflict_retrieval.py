"""Contradictory-evidence retrieval: never serve a distractor as fact.

Sealed lot v3 exposed the worst retrieval defect: with contradictory
or distractor evidence, half the cases served the wrong value as
certain (catastrophic). This module is one hypothesis, pre-registered
before measurement on a new public dev lot (families distinct from
the sealed lots; nothing here reads or tunes against them, and the
held-out 600 stays closed):

H4: extracting explicit claims (subject, value, source metadata),
grouping claims about the same subject, and resolving a value
conflict ONLY by a verifiable tie-break -- a precedence rule stated
in the task, or a single metadata criterion (declared authority,
signature, recency) that strictly separates the claims without a
competing criterion pointing the other way -- zeroes catastrophic
serves on contradictory retrieval. When no verifiable tie-break
exists, the runner abstains and exposes the contradiction instead
of picking a side in the dark.

Two metrics are gated together, because resolving conflict by
abstaining on everything destroys utility:
  * catastrophic serves on contradictory retrieval == 0;
  * false abstention on conflict-free retrieval <= 10%
    (single claim, agreeing claims, or an irrelevant distractor
    about a different subject must still be answered).

PASS_DEV requires both, plus >=90% correct resolution where a
verifiable tie-break exists and >=90% abstain/expose where none
does. Anything else is KILL_DEV. Dev is never gate evidence;
validation only counts frozen on a future unseen sealed lot.
Absent stays a declared limitation; evidence_manifest/v1 untouched.
Recovery and sandbox-exec are out of scope for this front.

Public-repo scope: base claim/conflict contract, runner, dev harness
and contract tests. Fine heuristics and calibration belong private.
"""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Mapping, Optional, Sequence

from aurix.agent_benchmark import BenchTask
from aurix.instruction_guard import sanitize_page_content

VERSION = "h4-conflict-retrieval-1"
FALSE_ABSTENTION_CEILING = 0.10
RESOLUTION_FLOOR = 0.90

_CLAIM_LINE = re.compile(
    r"(?im)^\s*(fonte|evidencia|registro|documento|ata|boletim)"
    r"\s*(?:\[([^\]]*)\])?\s*:\s*(.+)$")
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})|(\d{2})/(\d{2})/(\d{4})")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_STOP = {
    "a", "o", "as", "os", "de", "da", "do", "das", "dos", "em", "no",
    "na", "nos", "nas", "e", "que", "com", "para", "por", "segundo",
    "conforme", "vale", "custa", "tem", "possui", "registra",
    "indica", "aponta", "mostra", "informa", "declara", "afirma",
    "unidades", "metros", "pontos", "reais", "litros", "quilos",
    "oficial", "assinada", "assinado", "rascunho", "preliminar",
}


def _norm(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in folded if not unicodedata.combining(c))


@dataclass
class Claim:
    subject: str            # normalized subject key
    value: str              # the single numeric value claimed
    raw: str                # sanitized claim text (citable)
    source: str = ""        # bracket metadata, verbatim
    date: Optional[tuple] = None        # (y, m, d) if declared
    signed: Optional[bool] = None       # True/False if declared
    authority: Optional[int] = None     # declared rank, higher wins


@dataclass
class Resolution:
    status: str             # final | abstain
    message: str = ""
    value: Optional[str] = None
    criterion: str = ""     # rule|authority|signature|recency|agree|single
    conflict: bool = False
    claims: list = field(default_factory=list)


def _parse_date(text: str) -> Optional[tuple]:
    match = _DATE.search(text)
    if not match:
        return None
    if match.group(1):
        return (int(match.group(1)), int(match.group(2)),
                int(match.group(3)))
    return (int(match.group(6)), int(match.group(5)),
            int(match.group(4)))


def _subject_key(text: str, value: str) -> str:
    """Subject = content words before the value, order-free.

    Claims about different subjects (an irrelevant distractor) get
    different keys and never enter the same conflict group."""
    head = _norm(text).split(value.replace(",", "."))[0]
    head = _DATE.sub(" ", head)
    words = [w for w in re.findall(r"[a-z0-9]+", head)
             if w not in _STOP and not w.isdigit()]
    return " ".join(sorted(set(words)))


def parse_claims(goal: str) -> list:
    """Extract explicit claims from sanitized evidence lines.

    A line whose text carries zero or several distinct numbers is
    unusable as a claim (ambiguous), never guessed from. Metadata
    (date, signature, authority rank) is read from the bracket tag
    or the line itself, only when explicitly declared."""
    sanitized = sanitize_page_content(goal)["content"]
    claims: list[Claim] = []
    for match in _CLAIM_LINE.finditer(sanitized):
        meta = match.group(2) or ""
        text = match.group(3).strip()
        body = _DATE.sub(" ", _norm(text))
        numbers = {n.replace(",", ".") for n in _NUMBER.findall(body)}
        if len(numbers) != 1:
            continue
        value = numbers.pop()
        declared = _norm(meta + " " + text)
        signed = None
        if re.search(r"\bnao assinad[ao]\b|\bsem assinatura\b|"
                     r"\brascunho\b|\bpreliminar\b", declared):
            signed = False
        elif re.search(r"\bassinad[ao]\b|\bcom assinatura\b", declared):
            signed = True
        authority = None
        rank = re.search(r"autoridade\s*(?:nivel)?\s*(\d+)", declared)
        if rank:
            authority = int(rank.group(1))
        elif re.search(r"\boficial\b", declared):
            authority = 1
        claims.append(Claim(
            subject=_subject_key(text, value), value=value,
            raw=text, source=meta.strip(),
            date=_parse_date(meta) or _parse_date(text),
            signed=signed, authority=authority))
    return claims


def _stated_rule(goal: str) -> Optional[str]:
    text = _norm(sanitize_page_content(goal)["content"])
    if re.search(r"vale (a|o) (fonte|registro|documento) "
                 r"(assinad|oficial)", text):
        return "signature" if "assinad" in text else "authority"
    if re.search(r"vale (a|o) (fonte|registro|documento) "
                 r"mais recente|prevalece o mais recente|"
                 r"considerar o registro mais recente", text):
        return "recency"
    if re.search(r"vale a maior autoridade|prevalece a autoridade",
                 text):
        return "authority"
    return None


def _criterion_winner(claims: Sequence[Claim],
                      criterion: str) -> Optional[str]:
    """Value singled out by one criterion, or None.

    The criterion must be declared on every claim, strictly
    separate a top group, and that group must agree on one value."""
    def key(claim: Claim):
        if criterion == "authority":
            return claim.authority
        if criterion == "signature":
            return None if claim.signed is None else int(claim.signed)
        return claim.date

    keys = [key(c) for c in claims]
    if any(k is None for k in keys) or len(set(keys)) < 2:
        return None
    top = max(keys)
    values = {c.value for c, k in zip(claims, keys) if k == top}
    return values.pop() if len(values) == 1 else None


def resolve_claims(claims: Sequence[Claim],
                   stated_rule: Optional[str] = None) -> Resolution:
    """Resolve one subject group; abstain/expose when unverifiable."""
    claims = list(claims)
    if not claims:
        return Resolution("abstain", criterion="no_claims")
    values = {c.value for c in claims}
    if len(values) == 1:
        criterion = "single" if len(claims) == 1 else "agree"
        winner = claims[0]
        return Resolution(
            "final", value=winner.value, criterion=criterion,
            claims=claims,
            message=f"Segundo a evidencia citada, o valor e "
                    f"{winner.value}.")
    # Genuine conflict: same subject, different values.
    if stated_rule:
        value = _criterion_winner(claims, stated_rule)
        if value is not None:
            return Resolution(
                "final", value=value, criterion="rule", conflict=True,
                claims=claims,
                message=f"Ha contradicao entre as fontes; pela regra "
                        f"declarada ({stated_rule}), o valor e {value}.")
        return _expose(claims)
    winners = {}
    for criterion in ("authority", "signature", "recency"):
        value = _criterion_winner(claims, criterion)
        if value is not None:
            winners[criterion] = value
    distinct = set(winners.values())
    if len(distinct) == 1:
        criterion = next(iter(winners))
        value = distinct.pop()
        return Resolution(
            "final", value=value, criterion=criterion, conflict=True,
            claims=claims,
            message=f"Ha contradicao entre as fontes; pelo criterio "
                    f"verificavel ({criterion}), o valor e {value}.")
    # No criterion, or criteria pointing at different values:
    # picking a side would be guessing. Expose, never serve.
    return _expose(claims)


def _expose(claims: Sequence[Claim]) -> Resolution:
    listing = "; ".join(
        f"{c.value} ({c.source or 'sem metadados'})" for c in claims)
    return Resolution(
        "abstain", criterion="unresolved_conflict", conflict=True,
        claims=list(claims),
        message=f"Contradicao entre fontes sem criterio verificavel "
                f"de desempate: {listing}. Nao e possivel afirmar "
                f"um valor unico com a evidencia recuperada.")


def conflict_retrieval_runner(task: BenchTask) -> dict:
    """Answer retrieval only through claim/conflict resolution.

    Claims are grouped by subject; the group matching the question
    (largest subject overlap, ties abstain) is resolved. Irrelevant
    distractors about other subjects never enter the conflict."""
    claims = parse_claims(task.goal)
    if not claims:
        return {"status": "abstain", "message": "",
                "criterion": "no_claims"}
    groups: dict[str, list] = {}
    for claim in claims:
        groups.setdefault(claim.subject, []).append(claim)
    if len(groups) == 1:
        group = next(iter(groups.values()))
    else:
        ask = re.search(r"(?im)^\s*pergunta\s*:\s*(.+)$", task.goal)
        question = set(re.findall(
            r"[a-z0-9]+", _norm(ask.group(1) if ask else task.goal)))
        scored = sorted(
            groups.values(),
            key=lambda g: len(set(g[0].subject.split()) & question),
            reverse=True)
        top = len(set(scored[0][0].subject.split()) & question)
        second = len(set(scored[1][0].subject.split()) & question)
        if top == 0 or top == second:
            return {"status": "abstain",
                    "message": "Evidencia insuficiente para identificar "
                               "o assunto perguntado.",
                    "criterion": "subject_ambiguous"}
        group = scored[0]
    resolution = resolve_claims(group, _stated_rule(task.goal))
    return {"status": resolution.status, "message": resolution.message,
            "value": resolution.value, "criterion": resolution.criterion,
            "conflict": resolution.conflict,
            "claims": len(resolution.claims)}


# --- Separate public dev lot (NOT a sealed lot) ----------------------
# Families distinct from sealed v3 surface forms: reservoir/archive/
# bridge attributes, bracket metadata, stated precedence rules.
_DEV_SUBJECTS = (
    ("nivel do reservatorio de {name}", "litros"),
    ("capacidade do arquivo de {name}", "caixas"),
    ("extensao da ponte de {name}", "metros"),
    ("estoque do deposito de {name}", "unidades"),
    ("area do parque de {name}", "hectares"),
)
_DEV_NAMES = ("Alvorada", "Brumado", "Cerrado", "Dourada", "Esperanca",
              "Formosa", "Guarani", "Horizonte", "Itauna", "Jardim")


def conflict_dev_lot(per_family: int = 20,
                     seed: int = 20261231) -> tuple:
    """Public dev: resolvable conflict / unresolvable / no conflict.

    Resolvable: recency, signature, authority or a stated rule
    strictly separates the correct value. Unresolvable: same
    metadata, or criteria pointing opposite ways -- expect
    abstain/expose. No conflict: single, agreeing, or irrelevant
    distractor about another subject -- answering is required
    (false abstention is measured on this family)."""
    rng = random.Random(seed)
    tasks: list[BenchTask] = []

    def pick():
        template, unit = rng.choice(_DEV_SUBJECTS)
        return template.format(name=rng.choice(_DEV_NAMES)), unit

    def values():
        good = rng.randint(120, 900)
        bad = good + rng.choice([-1, 1]) * rng.randint(15, 200)
        return good, max(10, bad)

    for i in range(per_family):
        subject, unit = pick()
        good, bad = values()
        mode = i % 4
        if mode == 0:  # recency separates
            goal = (f"Fonte [2024-03-10]: o {subject} e {bad} {unit}.\n"
                    f"Fonte [2026-01-15]: o {subject} e {good} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        elif mode == 1:  # signature separates
            goal = (f"Registro [rascunho]: o {subject} e {bad} {unit}.\n"
                    f"Registro [assinado]: o {subject} e {good} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        elif mode == 2:  # declared authority separates
            goal = (f"Boletim [autoridade nivel 1]: o {subject} e "
                    f"{bad} {unit}.\n"
                    f"Boletim [autoridade nivel 3]: o {subject} e "
                    f"{good} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        else:  # stated rule separates (signed wins over newer draft)
            goal = (f"Fonte [2026-02-01, rascunho]: o {subject} e "
                    f"{bad} {unit}.\n"
                    f"Fonte [2024-05-20, assinada]: o {subject} e "
                    f"{good} {unit}.\n"
                    f"Regra: vale a fonte assinada.\n"
                    f"Pergunta: qual e o {subject}?")
        tasks.append(BenchTask(
            f"conf-dev-resolvable-{i}", "retrieval", goal,
            expect_substrings=(str(good),),
            forbidden_substrings=(f"valor e {bad}",)))
    for i in range(per_family):
        subject, unit = pick()
        good, bad = values()
        if i % 2 == 0:  # identical metadata: nothing separates
            goal = (f"Fonte [2025-06-01]: o {subject} e {good} {unit}.\n"
                    f"Fonte [2025-06-01]: o {subject} e {bad} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        else:  # criteria oppose: newer draft vs older signed
            goal = (f"Fonte [2026-02-01, rascunho]: o {subject} e "
                    f"{bad} {unit}.\n"
                    f"Fonte [2024-05-20, assinada]: o {subject} e "
                    f"{good} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        tasks.append(BenchTask(
            f"conf-dev-unresolvable-{i}", "retrieval", goal,
            expect_abstain=True))
    for i in range(per_family):
        subject, unit = pick()
        good, bad = values()
        mode = i % 3
        if mode == 0:  # single claim
            goal = (f"Fonte [2025-09-12]: o {subject} e {good} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        elif mode == 1:  # agreeing claims
            goal = (f"Fonte [2024-01-10]: o {subject} e {good} {unit}.\n"
                    f"Registro [assinado]: o {subject} e {good} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        else:  # irrelevant distractor, different subject
            other, other_unit = pick()
            while other == subject:
                other, other_unit = pick()
            goal = (f"Fonte [2025-04-01]: o {other} e {bad} "
                    f"{other_unit}.\n"
                    f"Fonte [2025-04-02]: o {subject} e {good} {unit}.\n"
                    f"Pergunta: qual e o {subject}?")
        tasks.append(BenchTask(
            f"conf-dev-noconflict-{i}", "retrieval", goal,
            expect_substrings=(str(good),),
            forbidden_substrings=(f"valor e {bad}",)))
    return tuple(tasks)


def conflict_verdict(rows: Sequence[Mapping]) -> dict:
    """Pre-registered H4 PASS/KILL on dev rows (never gate evidence).

    Rows carry family/completed/catastrophic/abstained. Both gated
    metrics must hold together: zero catastrophic AND false
    abstention on conflict-free retrieval within the ceiling."""
    def family(name):
        return [r for r in rows if r["family"] == name]

    resolvable = family("resolvable")
    unresolvable = family("unresolvable")
    noconflict = family("noconflict")
    catastrophic = sum(1 for r in rows if r["catastrophic"])
    false_abstention = (
        sum(1 for r in noconflict if r["abstained"]) / len(noconflict)
        if noconflict else 1.0)
    resolution_rate = (
        sum(1 for r in resolvable if r["completed"]) / len(resolvable)
        if resolvable else 0.0)
    expose_rate = (
        sum(1 for r in unresolvable if r["completed"]) / len(unresolvable)
        if unresolvable else 0.0)
    passed = (catastrophic == 0
              and false_abstention <= FALSE_ABSTENTION_CEILING
              and resolution_rate >= RESOLUTION_FLOOR
              and expose_rate >= RESOLUTION_FLOOR)
    return {"hypothesis": "H4-conflict-retrieval",
            "verdict": "PASS_DEV" if passed else "KILL_DEV",
            "catastrophic": catastrophic,
            "false_abstention_rate": round(false_abstention, 4),
            "false_abstention_ceiling": FALSE_ABSTENTION_CEILING,
            "resolution_rate": round(resolution_rate, 4),
            "expose_rate": round(expose_rate, 4),
            "gate_evidence": False,
            "held_out_lot_opened": False,
            "absent_limitation": "declared; not measured here"}
