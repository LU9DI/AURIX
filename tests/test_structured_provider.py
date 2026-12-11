import json

from aurix.orchestrator import Orchestrator
from aurix.providers.factory import create_provider
from aurix.providers.structured import StructuredProvider, _candidate_terms


def _workspace(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "billing.py").write_text(
        "def calculate_invoice_total(items):\n"
        "    return sum(item.price for item in items)\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    return tmp_path


def test_candidate_terms_rank_identifiers_and_quoted_terms_first():
    terms = _candidate_terms(
        "Where is calculate_invoice_total defined and what does `tax_rate` do?"
    )
    assert terms[0] == "tax_rate"
    assert "calculate_invoice_total" in terms
    assert "where" not in [term.casefold() for term in terms]


def test_structured_provider_answers_with_cited_evidence(tmp_path):
    result = Orchestrator(
        StructuredProvider(), workspace=_workspace(tmp_path), max_steps=6
    ).run("Where is calculate_invoice_total defined?")
    assert result.status == "completed"
    assert "src/billing.py:1" in result.message
    assert "calculate_invoice_total" in result.message
    tools = [item.get("tool") for item in result.trace]
    assert tools[:3] == ["inspect_project", "search_text", "read_file"]


def test_structured_provider_is_deterministic(tmp_path):
    workspace = _workspace(tmp_path)
    first = Orchestrator(StructuredProvider(), workspace=workspace).run(
        "Where is calculate_invoice_total defined?"
    )
    second = Orchestrator(StructuredProvider(), workspace=workspace).run(
        "Where is calculate_invoice_total defined?"
    )
    assert first.message == second.message
    assert first.steps == second.steps


def test_structured_provider_refuses_to_fake_a_code_change(tmp_path):
    result = Orchestrator(
        StructuredProvider(), workspace=_workspace(tmp_path), max_steps=6
    ).run("Fix calculate_invoice_total to apply discounts")
    assert result.status == "needs_context"
    assert "does not generate code" in result.message
    assert "src/billing.py:1" in result.message


def test_structured_provider_admits_missing_evidence(tmp_path):
    result = Orchestrator(
        StructuredProvider(), workspace=_workspace(tmp_path), max_steps=8
    ).run("Where is nonexistent_symbol_xyz defined?")
    assert result.status == "needs_context"
    assert "evidence found" in result.message


def test_structured_provider_emits_valid_orchestrator_json():
    provider = StructuredProvider()
    payload = json.loads(provider.generate("Task:\nWhere is alpha_beta defined?"))
    assert payload == {
        "status": "tool_call",
        "tool": "inspect_project",
        "arguments": {},
    }


def test_factory_selects_structured_provider():
    assert isinstance(create_provider("structured"), StructuredProvider)
    assert isinstance(create_provider("cpu-structured"), StructuredProvider)


def test_structured_provider_reuse_across_runs_resets_search_state(tmp_path):
    workspace = _workspace(tmp_path)
    provider = StructuredProvider()
    for _ in range(3):
        result = Orchestrator(provider, workspace=workspace).run(
            "Where is calculate_invoice_total defined?"
        )
        assert result.status == "completed"
        assert "src/billing.py:1" in result.message
