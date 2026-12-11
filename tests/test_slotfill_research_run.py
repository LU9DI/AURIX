"""The slotfill research runner's corpus-size knob (measurement only)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

RUN_PY = Path(__file__).resolve().parents[1] / "research" / "slotfill" / "run.py"


def _load_run():
    spec = importlib.util.spec_from_file_location("slotfill_run", RUN_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fake_result(instance, corpus, *, confirm):
    assert confirm is True
    return {
        "instance_id": instance.instance_id,
        "status": "verified_proposal",
        "candidates_tried": 1,
        "composed_candidates_tried": 0,
        "proposal_kind": "single_mold",
        "proposal_line": "return value",
        "proposal": "not written to the report",
    }


def test_corpus_limit_is_passed_through_and_reported(tmp_path, monkeypatch):
    run = _load_run()
    seen = {}

    def fake_corpus(workspace, *, limit, exclude):
        seen["limit"] = limit
        seen["exclude"] = exclude
        return ["def f():\n    return 1\n"] * 3

    monkeypatch.setattr(run, "corpus_from_workspace", fake_corpus)
    monkeypatch.setattr(run, "propose_slotfill_repair", _fake_result)
    out = tmp_path / "report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["run.py", "--real-corpus", "--corpus-limit", "200", "--output", str(out)],
    )
    run.main()
    report = json.loads(out.read_text(encoding="utf-8"))
    assert seen == {"limit": 200, "exclude": ["aurix/evaluation/slotfill.py"]}
    # The label reports files actually read, not the requested limit.
    assert report["corpus_modules"] == 3
    assert report["corpus_limit"] == 200
    assert report["corpus_kind"] == "repository-3-files"
    assert all("proposal" not in r for r in report["results"])


@pytest.mark.parametrize(
    "argv",
    [
        ["run.py", "--corpus-limit", "100"],
        ["run.py", "--real-corpus", "--corpus-limit", "0"],
        ["run.py", "--real-corpus", "--corpus-limit", "201"],
    ],
)
def test_invalid_corpus_limit_combinations_fail(argv, monkeypatch):
    run = _load_run()
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit):
        run.main()
