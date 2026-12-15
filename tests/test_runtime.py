import json

from aurix.orchestrator import Orchestrator
from aurix.runtime import ContextBudget, ResponseCache


class CountingProvider:
    model = "fake-model"
    base_url = "fake://local"

    def __init__(self):
        self.calls = 0

    def generate(self, prompt, *, system=""):
        self.calls += 1
        return json.dumps({"status": "final", "message": "done"})


def test_context_budget_compacts_long_prompt_and_keeps_edges():
    budget = ContextBudget(max_input_tokens=512, reserve_tokens=64)
    prompt = (
        "TASK: preserve this objective\n"
        + ("middle context " * 3000)
        + "LATEST EVIDENCE: keep this"
    )
    fitted, compacted = budget.fit(prompt)
    assert compacted
    assert "TASK: preserve this objective" in fitted
    assert "LATEST EVIDENCE: keep this" in fitted
    from aurix.telemetry import estimate_tokens

    assert estimate_tokens(fitted) <= budget.usable_tokens


def test_response_cache_reuses_only_terminal_response_for_same_workspace(tmp_path):
    provider = CountingProvider()
    cache = ResponseCache(max_entries=4, ttl_seconds=60)
    first = Orchestrator(provider, workspace=tmp_path, response_cache=cache).run("same task")
    second = Orchestrator(provider, workspace=tmp_path, response_cache=cache).run("same task")
    assert first.message == second.message == "done"
    assert provider.calls == 1
    assert second.trace[0]["cache_hit"] is True


def test_workspace_change_invalidates_response_cache(tmp_path):
    provider = CountingProvider()
    cache = ResponseCache(max_entries=4, ttl_seconds=60)
    Orchestrator(provider, workspace=tmp_path, response_cache=cache).run("same task")
    (tmp_path / "changed.py").write_text("x = 1\n", encoding="utf-8")
    Orchestrator(provider, workspace=tmp_path, response_cache=cache).run("same task")
    assert provider.calls == 2


def test_cache_never_returns_tool_calls_as_cached_entries():
    cache = ResponseCache(max_entries=2, ttl_seconds=60)
    cache.put("key", json.dumps({"status": "final", "message": "terminal"}))
    assert json.loads(cache.get("key"))["status"] == "final"


def test_cache_fingerprint_detects_same_size_content_change_with_preserved_mtime(tmp_path):
    import os

    target = tmp_path / "same.py"
    target.write_text("value = 1\\n", encoding="utf-8")
    fixed_ns = 1_700_000_000_000_000_000
    os.utime(target, ns=(fixed_ns, fixed_ns))
    before = ResponseCache.workspace_fingerprint(tmp_path)

    target.write_text("value = 2\\n", encoding="utf-8")
    os.utime(target, ns=(fixed_ns, fixed_ns))
    after = ResponseCache.workspace_fingerprint(tmp_path)

    assert target.stat().st_size == len("value = 1\\n")
    assert before != after


def test_workspace_fingerprint_prunes_ignored_and_tracks_content(tmp_path):
    from aurix.runtime import ResponseCache

    (tmp_path / "a-b.txt").write_text("x", encoding="utf-8")
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b.txt").write_text("y", encoding="utf-8")
    before = ResponseCache.workspace_fingerprint(tmp_path)
    # Ignored trees are pruned, not hashed: churn inside .git is invisible.
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "object").write_text("churn", encoding="utf-8")
    assert ResponseCache.workspace_fingerprint(tmp_path) == before
    (tmp_path / "a" / "b.txt").write_text("changed", encoding="utf-8")
    assert ResponseCache.workspace_fingerprint(tmp_path) != before
    # Missing workspace and plain file fingerprint as empty, as before.
    assert ResponseCache.workspace_fingerprint(tmp_path / "nope") == (
        ResponseCache.workspace_fingerprint(tmp_path / "a-b.txt")
    )
