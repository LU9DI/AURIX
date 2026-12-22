"""Native cooperative deadline: fail-closed abstention (AZTI 161 gate)."""

import json
import time

import pytest

from aurix.orchestrator import Orchestrator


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


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), True, "5"])
def test_invalid_deadline_rejected(tmp_path, bad):
    with pytest.raises(ValueError):
        Orchestrator(CountingProvider(FINAL), workspace=tmp_path, deadline_seconds=bad)
    with pytest.raises(ValueError):
        Orchestrator(CountingProvider(FINAL), workspace=tmp_path).run(
            "task", deadline_seconds=bad
        )
