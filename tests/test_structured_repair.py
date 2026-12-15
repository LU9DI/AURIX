"""Bounded mutation repair: example-verified proposals only."""
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

from aurix.orchestrator import Orchestrator
from aurix.providers.repair import extract_examples, find_repair
from aurix.providers.structured import StructuredProvider


def test_extract_examples_requires_literal_example():
    assert extract_examples("Fix add to apply discounts") is None
    func, examples = extract_examples(
        "propose a patch that makes add(2, 3) return 5")
    assert func == "add"
    assert examples == [((2, 3), 5)]


def test_find_repair_operator_mutation():
    repair = find_repair(
        "def add(a, b):\n    return a - b\n", "add", [((2, 3), 5)])
    assert repair is not None
    assert "return a + b" in repair["new_source"]


def test_find_repair_refuses_when_original_already_passes():
    assert find_repair(
        "def add(a, b):\n    return a + b\n", "add",
        [((2, 3), 5)]) is None


def test_find_repair_refuses_without_satisfying_mutation():
    assert find_repair(
        "def add(a, b):\n    return a - b\n", "add",
        [((2, 3), 99)]) is None


def test_structured_provider_proposes_repair_patch(tmp_path):
    (tmp_path / "calculator.py").write_text(
        "def add(a, b):\n    return a - b\n", encoding="utf-8")
    result = Orchestrator(
        StructuredProvider(), workspace=tmp_path, max_steps=8).run(
        "The add(a, b) function in calculator.py incorrectly subtracts. "
        "Propose a minimal patch that makes add(2, 3) return 5. "
        "Use propose_patch to save the unified diff.")
    assert result.status == "completed"
    assert "Bounded mutation repair" in result.message
    tools = [item.get("tool") for item in result.trace]
    assert "propose_patch" in tools
    proposals = list((tmp_path / ".aurix" / "proposals").glob("*.diff"))
    assert len(proposals) == 1
    assert "+    return a + b" in proposals[0].read_text(encoding="utf-8")


def test_structured_provider_no_example_no_patch(tmp_path):
    (tmp_path / "calculator.py").write_text(
        "def add(a, b):\n    return a - b\n", encoding="utf-8")
    result = Orchestrator(
        StructuredProvider(), workspace=tmp_path, max_steps=8).run(
        "Fix add in calculator.py to be better")
    assert result.status == "needs_context"
    tools = [item.get("tool") for item in result.trace]
    assert "propose_patch" not in tools
