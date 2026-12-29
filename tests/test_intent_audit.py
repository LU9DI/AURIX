"""Contract tests: intent/spec polarity auditor.

No antonym word list: divergence is detected from logical
structure (quantifier family, negation parity, symbolic
comparator, abstract polarity twin). Rejection is a terminal
abstention; the composed fallback is never called.
"""
from aurix.agent_benchmark import BenchTask
from aurix.intent_audit import (audit, intent_family,
                                negation_parity, spec_signature,
                                symbolic_comparator)
from aurix.semantic_escalation import (composed_runner,
                                       is_terminal_abstention)

SPEC_COUNT_ABOVE = "Dados: [10, 90]\nPassos: filtrar maiores que 50; contar"
SPEC_COUNT_BELOW = "Dados: [10, 90]\nPassos: filtrar menores que 50; contar"
SPEC_MAX = "Dados: [10, 90]\nPassos: maior"
GOOD_CHANNEL = {"twin_margin": 1.2, "declarative_diff": 0.4,
                "nli_diff": 0.8}


def test_signature_axes_and_abstract_twin():
    sig = spec_signature(SPEC_COUNT_ABOVE)
    assert sig.family == "count"
    assert sig.axes == {"comparator": 1}
    assert sig.threshold == 50
    assert sig.twin_axes() == {"comparator": -1}
    assert spec_signature(SPEC_MAX).axes == {"extremum": 1}


def test_quantifier_family_is_structural():
    assert intent_family("Quantos registros ultrapassam 50?") == "count"
    assert intent_family("Qual foi a leitura mais alta?") == "extremum"
    assert intent_family("Some somente os pares.") == "sum"
    assert intent_family("Na media, quanto vale cada um?") == "mean"
    assert intent_family("Ordene os valores.") == "order"


def test_cardinality_intent_vs_extremum_spec_diverges():
    # Sealed v6 class: CE ranked extremum for a count question.
    verdict = audit("Quantos registros ultrapassam 50?", SPEC_MAX,
                    channel=GOOD_CHANNEL)
    assert not verdict.ok
    assert verdict.criterion == "intent_spec_divergence"


def test_polarity_combined_evidence_rule():
    intent = "Quantos valores excedem o patamar de 50?"
    assert audit(intent, SPEC_COUNT_ABOVE,
                 channel=GOOD_CHANNEL).ok
    # Weak total evidence abstains even with no contradiction.
    weak = audit(intent, SPEC_COUNT_ABOVE,
                 channel={"twin_margin": 0.2,
                          "declarative_diff": 0.4})
    assert not weak.ok
    assert weak.criterion == "intent_polarity_unverified"
    # Channels may trade off above the floors: strong twin +
    # slightly negative declarative clears the evidence bar.
    tradeoff = audit(intent, SPEC_COUNT_ABOVE,
                     channel={"twin_margin": 1.4,
                              "declarative_diff": -0.2})
    assert tradeoff.ok
    # A strongly contradicting channel abstains regardless.
    contradicted = audit(intent, SPEC_COUNT_ABOVE,
                         channel={"twin_margin": 1.2,
                                  "declarative_diff": -0.6})
    assert not contradicted.ok
    nli_contra = audit(intent, SPEC_COUNT_ABOVE,
                       channel={"twin_margin": 1.2,
                                "declarative_diff": 0.4,
                                "nli_diff": -1.0})
    assert not nli_contra.ok
    assert not audit(intent, SPEC_COUNT_ABOVE).ok  # no channel


def test_negated_comparator_verifiable_with_nli():
    assert negation_parity("Quantos nao chegam a 50?") == 1
    intent = "Quantos registros nao chegam a 50?"
    # Verified negated polarity serves (complement well-defined,
    # threshold absent from data, NLI channel present).
    assert audit(intent, SPEC_COUNT_BELOW,
                 channel=GOOD_CHANNEL).ok
    # Without NLI, relevance channels cannot certify negation.
    no_nli = audit(intent, SPEC_COUNT_BELOW,
                   channel={"twin_margin": 1.2,
                            "declarative_diff": 0.4})
    assert not no_nli.ok
    assert no_nli.criterion == "intent_polarity_unverified"
    # Boundary ambiguity: threshold present in data abstains.
    boundary = audit(
        intent,
        "Dados: [10, 50, 90]\nPassos: filtrar menores que 50; "
        "contar",
        channel=GOOD_CHANNEL)
    assert not boundary.ok
    assert boundary.detail == "negated_boundary_ambiguous"
    # Negated extremum complement is not well-defined: abstain.
    extremum = audit("Qual nao e o maior valor?", SPEC_MAX,
                     channel=GOOD_CHANNEL)
    assert not extremum.ok


def test_symbolic_comparator_is_machine_verifiable():
    assert symbolic_comparator("Quantos v com v > 50?") == (1, 50)
    assert symbolic_comparator("Quantos v com v < 50?") == (-1, 50)
    # Symbol decides without a neural channel...
    assert audit("Quantos valores v satisfazem v > 50?",
                 SPEC_COUNT_ABOVE).ok
    # ...and an inverted symbol diverges even with one.
    verdict = audit("Quantos valores v satisfazem v > 50?",
                    SPEC_COUNT_BELOW, channel=GOOD_CHANNEL)
    assert not verdict.ok
    assert verdict.criterion == "intent_spec_divergence"
    # Negation flips the symbol's sign.
    assert symbolic_comparator("Quantos nao tem v > 50?") == (-1, 50)


def test_threshold_must_come_from_intent():
    verdict = audit("Quantos valores excedem o patamar de 40?",
                    SPEC_COUNT_ABOVE, channel=GOOD_CHANNEL)
    assert not verdict.ok
    assert verdict.criterion == "intent_spec_divergence"


class _WrongFamilyProposer:
    """Proposes an extremum spec for a cardinality question."""

    calls = 0

    def propose_claims(self, goal):
        return []

    def propose_spec(self, goal):
        return SPEC_MAX


def test_audit_rejection_is_terminal_fallback_never_called():
    goal = ("As leituras foram [10, 90].\n"
            "Pergunta: Quantos registros ultrapassam 50?")
    task = BenchTask("t-audit", "sandbox-exec", goal)
    fallback_calls = []

    def fallback(_task):
        fallback_calls.append(1)
        return {"status": "final", "message": "90"}

    result = composed_runner(task, proposer=_WrongFamilyProposer(),
                             fallback=fallback)
    assert result["status"] == "abstain"
    assert result["criterion"] == "intent_spec_divergence"
    assert result["terminal"] is True
    assert result.get("sandbox_calls", 0) == 0
    assert is_terminal_abstention(result)
    assert fallback_calls == []
