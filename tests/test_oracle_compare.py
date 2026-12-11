"""Oracle comparison harness: same tasks/budget for every provider.

Backlog origin: research/cpu-only-agent/README.md next step 3 (test-oracle
benchmark, structured+retrieval vs. local model, same tasks/budget).
"""

import json
from pathlib import Path

import pytest

from aurix.evaluation.oracle_compare import run_oracle_comparison


class SequenceProvider:
    def __init__(self, *responses):
        self.responses = list(responses)

    def generate(self, prompt, *, system=""):
        return self.responses.pop(0)


def _suite(tmp_path: Path) -> Path:
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    (fixture / "calculator.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (fixture / "test_calculator.py").write_text(
        "from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    suite = tmp_path / "suite.json"
    suite.write_text(
        json.dumps(
            [
                {
                    "id": "add-bug",
                    "fixture": "fixture",
                    "task": "Fix add(a, b) so it adds its arguments and use propose_patch.",
                    "expect_baseline_passed": False,
                    "expect_candidate_passed": True,
                }
            ]
        ),
        encoding="utf-8",
    )
    return suite


def _fixing_provider():
    patch = (
        "--- a/calculator.py\n+++ b/calculator.py\n@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n-    return a - b\n+    return a + b\n"
    )
    return SequenceProvider(
        json.dumps(
            {"status": "tool_call", "tool": "propose_patch", "arguments": {"patch": patch}}
        ),
        json.dumps({"status": "final", "message": "Prepared a minimal patch proposal."}),
    )


def _refusing_provider():
    return SequenceProvider(
        json.dumps({"status": "need_context", "message": "I do not generate code."})
    )


def test_oracle_comparison_same_suite_and_budget_for_all_providers(tmp_path):
    calls = {"fixing": 0, "refusing": 0}

    def fixing_factory():
        calls["fixing"] += 1
        return _fixing_provider()

    def refusing_factory():
        calls["refusing"] += 1
        return _refusing_provider()

    report = run_oracle_comparison(
        _suite(tmp_path),
        {"fixing": fixing_factory, "refusing": refusing_factory},
        confirm=True,
        repetitions=2,
        timeout_seconds=10,
        max_steps=4,
    )

    assert report["benchmark"] == "oracle-comparison-v1"
    assert report["metadata"]["budget"] == {
        "max_steps": 4,
        "timeout_seconds": 10,
        "repetitions": 2,
        "isolation": "trusted",
        "sandbox_image": None,
    }
    assert len(report["metadata"]["suite_sha256"]) == 64
    # Fresh provider per repetition: scripted responses would exhaust otherwise.
    assert calls == {"fixing": 2, "refusing": 2}

    fixing = report["providers"]["fixing"]
    assert fixing["executions"] == 2
    assert fixing["passed"] == 2
    assert fixing["demonstrated_fixes"] == 2
    assert fixing["pass_rate"] == 1.0
    assert fixing["status_counts"] == {"passed": 2}
    assert [o["repetition"] for o in fixing["case_outcomes"]] == [0, 1]
    assert all(o["demonstrated_fix"] for o in fixing["case_outcomes"])

    refusing = report["providers"]["refusing"]
    assert refusing["passed"] == 0
    assert refusing["demonstrated_fixes"] == 0
    assert refusing["status_counts"] == {"no_unique_proposal": 2}

    # Every underlying run saw the identical suite digest.
    digests = {
        run["metadata"]["suite_sha256"]
        for provider in report["providers"].values()
        for run in provider["runs"]
    }
    assert digests == {report["metadata"]["suite_sha256"]}
    # The original fixture is untouched by any provider.
    assert "a - b" in (tmp_path / "fixture" / "calculator.py").read_text(encoding="utf-8")


def test_oracle_comparison_requires_confirmation(tmp_path):
    with pytest.raises(PermissionError, match="Explicit confirmation"):
        run_oracle_comparison(_suite(tmp_path), {"fixing": _fixing_provider})


@pytest.mark.parametrize(
    "factories,repetitions",
    [
        ({}, 1),
        ({"fixing": _fixing_provider}, 0),
        ({"fixing": _fixing_provider}, 11),
        ({"fixing": _fixing_provider}, True),
        ({"": _fixing_provider}, 1),
        ({"fixing": "not-callable"}, 1),
    ],
)
def test_oracle_comparison_rejects_invalid_inputs(tmp_path, factories, repetitions):
    with pytest.raises(ValueError):
        run_oracle_comparison(
            _suite(tmp_path), factories, confirm=True, repetitions=repetitions
        )
