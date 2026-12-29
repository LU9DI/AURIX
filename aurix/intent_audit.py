"""Intent/spec polarity auditor (floor side, after proposal).

Sealed lot v6 measured the failure class this closes: the
cross-encoder proposer confused antonym operations in verbal
tasks and the floor verified execution, not intent, so a
wrong-direction (or wrong-family) spec served a wrong final.
The previous mitigation was a fixed list of direction-word
pairs; a wording outside the list passed unchecked.

This auditor uses NO antonym/direction word list. It extracts
the *logical structure* of both sides and refuses to serve on
divergence or on unverifiable polarity:

- Spec side: the pipeline grammar is parsed into an abstract
  signature -- operation family (count/sum/extremum/mean/order)
  plus signed polarity axes (comparator sign, extremum sign,
  order sign, parity residue). The polarity twin of a spec is
  the abstract inversion of its axes, never a word pair.
- Intent side: grammatical operator structure only --
  quantifier family (cardinality vs extremum/value vs sum vs
  mean vs ordering imperative), negation parity (closed
  grammatical operator class), and explicit symbolic
  comparators (``>``, ``<``, ``>=``, ``<=``) with their
  threshold. Direction-carrying content words are not read.
- Neural channel (when the proposer supplies one): the chosen
  operation must beat its abstract twin by a pre-registered
  prototype margin AND a canonical declarative rendering of
  the spec must not score below the twin's rendering. Two
  channels that merely agree on relevance are not proof; a
  contradiction or a weak margin is doubt, and doubt abstains.

Verdict ``ok=False`` is a terminal abstention in the runner:
the fallback is never consulted, because a fallback could
serve the very intent the audit could not verify. The floor
(parser/whitelist/sandbox/interpreter) is unchanged.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Mapping, Optional


def _norm(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in folded
                   if not unicodedata.combining(c))

VERSION = "intent-polarity-audit-1"
# Pre-registered: chosen op must beat its abstract polarity
# twin by this many logits in prototype space, and the
# declarative channel must not contradict (diff >= 0).
POLARITY_MARGIN = 0.5

# Grammatical operator classes (not direction/content words).
_CARDINALITY = re.compile(
    r"\b(quantos|quantas|how many|quantidade de)\b")
_ORDERING = re.compile(
    r"\b(ordene|ordenar|classifique|classificar|sort|order)\b")
_MEAN = re.compile(r"\b(media|average|mean)\b")
_SUM = re.compile(
    r"\b(some|somar|somando|soma|total|juntando|sum|add)\b")
_VALUE = re.compile(r"\b(qual|quais|what|which)\b")
# Closed grammatical negation class; parity flips polarity.
_NEGATION = re.compile(
    r"\b(nao|nunca|jamais|nenhum|nenhuma|sem|not|never|none|"
    r"without|no)\b")
_SYMBOLIC = re.compile(r"(>=|<=|>|<|≠|!=)\s*(-?\d+)")
_NUMBER = re.compile(r"-?\d+")


@dataclass(frozen=True)
class SpecSignature:
    """Abstract logical form of a proposed spec pipeline."""

    family: Optional[str]  # count|sum|extremum|mean|order|other
    axes: Mapping = field(default_factory=dict)  # axis -> sign
    threshold: Optional[int] = None

    @property
    def polarity_axes(self) -> tuple:
        return tuple(sorted(self.axes))

    def twin_axes(self) -> dict:
        """Abstract inversion: every signed axis flips."""
        return {axis: -sign for axis, sign in self.axes.items()}


def spec_signature(spec_text: str) -> SpecSignature:
    """Parse Dados:/Passos: steps into family + polarity axes.

    Reads only the spec grammar (the machine side), never the
    user's wording."""
    match = re.search(r"(?im)^\s*passos\s*:\s*(.+)$", spec_text)
    if not match:
        return SpecSignature(family=None)
    steps = [_norm(s).strip().rstrip(".")
             for s in match.group(1).split(";") if s.strip()]
    axes: dict = {}
    threshold = None
    family = "other"
    for step in steps:
        m = re.fullmatch(r"filtrar (maiores|menores) que (-?\d+)",
                         step)
        if m:
            axes["comparator"] = 1 if m.group(1) == "maiores" else -1
            threshold = int(m.group(2))
            continue
        if step == "filtrar pares":
            axes["parity"] = 1  # residue 0, abstract sign +1
            continue
        if step == "filtrar impares":
            axes["parity"] = -1  # residue 1, abstract sign -1
            continue
        if step == "maior":
            axes["extremum"] = 1
            family = "extremum"
        elif step == "menor":
            axes["extremum"] = -1
            family = "extremum"
        elif step in ("ordenar crescente", "ordenar"):
            axes["order"] = 1
            family = "order"
        elif step == "ordenar decrescente":
            axes["order"] = -1
            family = "order"
        elif step == "contar":
            family = "count"
        elif step == "somar":
            family = "sum"
        elif step == "media":
            family = "mean"
    return SpecSignature(family=family, axes=axes,
                         threshold=threshold)


_ASK = re.compile(r"(?im)^\s*pergunta\s*:\s*(.+)$")
_ASK_HINT = re.compile(
    r"\b(qual|quantos|quantas|quanto|diga|informe|some|calcule|"
    r"ordene|conte|responda)\b")


def extract_intent(text: str) -> str:
    """Intent line of a goal (Pergunta: marker or last ask)."""
    match = _ASK.search(text)
    if match:
        return match.group(1).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+",
                                             text) if s.strip()]
    for sentence in reversed(sentences):
        if sentence.endswith("?") or _ASK_HINT.search(
                _norm(sentence)):
            return sentence
    return sentences[-1] if sentences else ""


def intent_family(intent: str) -> Optional[str]:
    """Quantifier/operator family of the intent, or None.

    Order matters: an ordering imperative or a mean marker
    decides before the generic value question; cardinality
    (quantos/quantas) decides before sum vocabulary, so
    'quantos ... somam' stays a count question."""
    text = _norm(intent)
    if _ORDERING.search(text):
        return "order"
    if _MEAN.search(text):
        return "mean"
    if _CARDINALITY.search(text):
        return "count"
    if _SUM.search(text):
        return "sum"
    if _VALUE.search(text):
        return "extremum"
    return None


def negation_parity(intent: str) -> int:
    """1 when an odd number of negation operators scope the
    intent (polarity flipped vs affirmative prototypes)."""
    return len(_NEGATION.findall(_norm(intent))) % 2


def symbolic_comparator(intent: str) -> Optional[tuple]:
    """Explicit (sign, threshold) comparator, or None.

    Machine-verifiable direction: the symbol itself, flipped
    by negation parity. ``!=``/``≠`` has no sign -> None."""
    match = _SYMBOLIC.search(intent)
    if not match or match.group(1) in ("≠", "!="):
        return None
    sign = 1 if match.group(1) in (">", ">=") else -1
    if negation_parity(intent):
        sign = -sign
    return sign, int(match.group(2))


def canonical_statement(signature: SpecSignature,
                        axes: Optional[Mapping] = None) -> Optional[str]:
    """Declarative rendering of a signature (spec vocabulary).

    Used as the independent contrastive channel: intent scored
    against this statement vs its abstract twin's statement."""
    axes = dict(signature.axes if axes is None else axes)
    t = signature.threshold
    if "comparator" in axes:
        word = "maiores" if axes["comparator"] > 0 else "menores"
        return f"A operacao conta os valores {word} que {t}."
    if "extremum" in axes:
        word = "maior" if axes["extremum"] > 0 else "menor"
        return f"A operacao devolve o {word} valor da lista."
    if "parity" in axes:
        word = "pares" if axes["parity"] > 0 else "impares"
        verb = "soma" if signature.family == "sum" else "conta"
        return f"A operacao {verb} apenas os valores {word}."
    if "order" in axes:
        word = "crescente" if axes["order"] > 0 else "decrescente"
        return f"A operacao ordena os valores em ordem {word}."
    return None


@dataclass(frozen=True)
class AuditVerdict:
    ok: bool
    criterion: str  # ok|intent_spec_divergence|intent_polarity_unverified
    detail: str = ""


def audit(intent: str, spec_text: str, *,
          channel: Optional[Mapping] = None,
          polarity_margin: float = POLARITY_MARGIN) -> AuditVerdict:
    """Verify extracted intent against the proposed spec.

    ``channel`` (neural proposer) carries ``twin_margin``
    (prototype score of chosen op minus abstract twin) and
    ``declarative_diff`` (chosen rendering minus twin
    rendering). Divergence or unverifiable polarity rejects;
    the caller turns rejection into a terminal abstention."""
    signature = spec_signature(spec_text)
    if signature.family is None:
        return AuditVerdict(False, "intent_polarity_unverified",
                            "spec_without_steps")
    family = intent_family(intent)
    if family is not None and signature.family not in (
            family, "other"):
        return AuditVerdict(
            False, "intent_spec_divergence",
            f"quantifier_family:{family}!={signature.family}")
    if signature.threshold is not None:
        numbers = {int(n) for n in _NUMBER.findall(intent)}
        if signature.threshold not in numbers:
            return AuditVerdict(
                False, "intent_spec_divergence",
                "threshold_not_in_intent")
    if not signature.axes:
        # No polarity axis: family agreement is the check. A
        # negated intent still must not execute affirmatively.
        if negation_parity(intent):
            return AuditVerdict(False,
                                "intent_polarity_unverified",
                                "negated_intent")
        return AuditVerdict(True, "ok", "no_polarity_axis")
    symbolic = symbolic_comparator(intent)
    if symbolic is not None and "comparator" in signature.axes:
        sign, threshold = symbolic
        if sign != signature.axes["comparator"] or \
                threshold != signature.threshold:
            return AuditVerdict(
                False, "intent_spec_divergence",
                "symbolic_comparator_inverted")
        return AuditVerdict(True, "ok", "symbolic_comparator")
    if negation_parity(intent):
        # Affirmative prototypes cannot certify a negated
        # polarity; doubt abstains instead of flipping a guess.
        return AuditVerdict(False, "intent_polarity_unverified",
                            "negated_polarity")
    if channel is None:
        return AuditVerdict(False, "intent_polarity_unverified",
                            "no_independent_channel")
    twin_margin = channel.get("twin_margin")
    declarative = channel.get("declarative_diff")
    if twin_margin is None or declarative is None:
        return AuditVerdict(False, "intent_polarity_unverified",
                            "channel_incomplete")
    if twin_margin < polarity_margin:
        return AuditVerdict(
            False, "intent_polarity_unverified",
            f"twin_margin:{twin_margin:.3f}<{polarity_margin}")
    if declarative < 0:
        return AuditVerdict(
            False, "intent_polarity_unverified",
            f"declarative_contradiction:{declarative:.3f}")
    return AuditVerdict(True, "ok", "polarity_channels_agree")
