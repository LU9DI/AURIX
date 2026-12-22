"""Native cooperative deadline: fail-closed abstention (AZTI 161 gate)."""

import json
import time

import pytest

from aurix.orchestrator import Orchestrator
from aurix.telemetry import JSONLTelemetry


class CountingProvider:
    def __init__(self, response, delay=0.0):
        self.response = response
        self.delay = delay
        self.calls = 0

    def generate(self, prompt, *, system=""):
        self.calls += 1
        if self.delay:
            time.sleep(self.delay)
        return self.response


FINAL = json.dumps({"status": "final", "message": "done"})
TOOL = json.dumps({"status": "tool_call", "tool": "list_files", "arguments": {}})


def test_deadline_zero_never_calls_provider(tmp_path):
    provider = CountingProvider(FINAL)
    result = Orchestrator(provider, workspace=tmp_path).run("task", deadline_seconds=0)
    assert result.status == "abstained_deadline"
    assert result.message == ""
    assert result.steps == 0
    assert provider.calls == 0


def test_deadline_from_constructor(tmp_path):
    provider = CountingProvider(FINAL)
    result = Orchestrator(provider, workspace=tmp_path, deadline_seconds=0).run("task")
    assert result.status == "abstained_deadline"
    assert provider.calls == 0


def test_generous_deadline_completes(tmp_path):
    provider = CountingProvider(FINAL)
    result = Orchestrator(provider, workspace=tmp_path).run("task", deadline_seconds=60)
    assert result.status == "completed"
    assert result.message == "done"
    assert provider.calls == 1


def test_no_deadline_unchanged(tmp_path):
    provider = CountingProvider(FINAL)
    result = Orchestrator(provider, workspace=tmp_path).run("task")
    assert result.status == "completed"


def test_late_final_is_discarded(tmp_path):
    provider = CountingProvider(FINAL, delay=0.2)
    result = Orchestrator(provider, workspace=tmp_path).run("task", deadline_seconds=0.05)
    assert result.status == "abstained_deadline"
    assert result.message == ""
    assert result.trace[-1]["deadline_exceeded"] is True


def test_late_tool_call_never_executes(tmp_path, monkeypatch):
    provider = CountingProvider(TOOL, delay=0.2)
    orch = Orchestrator(provider, workspace=tmp_path)
    executed = []
    monkeypatch.setattr(orch, "_call_tool", lambda *a: executed.append(a) or "{}")
    result = orch.run("task", deadline_seconds=0.05)
    assert result.status == "abstained_deadline"
    assert executed == []


def _last_telemetry_event(path):
    return json.loads(path.read_text(encoding="utf-8").strip().splitlines()[-1])


def test_deadline_zero_counts_no_violation(tmp_path):
    # Abstaining before any work starts is not a violation, even though
    # elapsed time is already past a zero deadline (issue #210).
    provider = CountingProvider(FINAL)
    telemetry_path = tmp_path / "telemetry.jsonl"
    result = Orchestrator(
        provider, workspace=tmp_path, telemetry=JSONLTelemetry(telemetry_path)
    ).run("task", deadline_seconds=0)
    assert result.status == "abstained_deadline"
    assert provider.calls == 0
    assert result.deadline_violations == 0
    event = _last_telemetry_event(telemetry_path)
    assert event["deadline_violations"] == 0
    assert event["deadline_seconds"] == 0


def test_late_provider_in_flight_counts_one_violation(tmp_path):
    # Regression for issue #210: deadline_violations was hardcoded to 0
    # even when a provider call in flight crossed the deadline.
    provider = CountingProvider(FINAL, delay=0.2)
    telemetry_path = tmp_path / "telemetry.jsonl"
    result = Orchestrator(
        provider,
        workspace=tmp_path,
        telemetry=JSONLTelemetry(telemetry_path),
        enable_response_cache=False,
    ).run("task", deadline_seconds=0.05)
    assert result.status == "abstained_deadline"
    assert provider.calls == 1
    assert result.deadline_violations == 1
    event = _last_telemetry_event(telemetry_path)
    assert event["deadline_violations"] == 1
    assert event["deadline_seconds"] == 0.05
    assert event["deadline_elapsed_seconds"] >= 0.2
    assert event["deadline_exceeded_by_seconds"] >= 0.15


def test_late_tool_in_flight_counts_one_violation(tmp_path, monkeypatch):
    provider = CountingProvider(TOOL)
    orch = Orchestrator(provider, workspace=tmp_path, enable_response_cache=False)

    def slow_tool(*args):
        time.sleep(0.2)
        return "{}"

    monkeypatch.setattr(orch, "_call_tool", slow_tool)
    result = orch.run("task", deadline_seconds=0.05)
    assert result.status == "abstained_deadline"
    assert result.deadline_violations == 1
    assert result.trace[-1]["deadline_exceeded"] is True


def test_late_memory_retrieval_counts_one_violation(tmp_path, monkeypatch):
    import aurix.orchestrator as orchestrator_module

    def slow_retrieve(*args, **kwargs):
        time.sleep(0.2)
        return []

    monkeypatch.setattr(orchestrator_module, "retrieve_memories", slow_retrieve)
    provider = CountingProvider(FINAL)
    result = Orchestrator(
        provider, workspace=tmp_path, memory_store=object()
    ).run("task", deadline_seconds=0.05)
    assert result.status == "abstained_deadline"
    assert provider.calls == 0
    assert result.deadline_violations == 1


def test_within_deadline_counts_no_violation(tmp_path):
    provider = CountingProvider(FINAL)
    result = Orchestrator(provider, workspace=tmp_path).run(
        "task", deadline_seconds=60
    )
    assert result.status == "completed"
    assert result.deadline_violations == 0


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), True, "5"])
def test_invalid_deadline_rejected(tmp_path, bad):
    with pytest.raises(ValueError):
        Orchestrator(CountingProvider(FINAL), workspace=tmp_path, deadline_seconds=bad)
    with pytest.raises(ValueError):
        Orchestrator(CountingProvider(FINAL), workspace=tmp_path).run(
            "task", deadline_seconds=bad
        )
