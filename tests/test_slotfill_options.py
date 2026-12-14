"""SlotfillOptions: anti-drift, igualdade, fail-closed, default intacto."""
import dataclasses
import inspect

import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import SlotfillOptions, propose_slotfill_repair

INST = SkillInstance(
    instance_id="options-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n")
CORPUS = ["def g(a, b):\n    return a + b\n"]


def test_options_mirror_signature():
    params = inspect.signature(propose_slotfill_repair).parameters
    fields = {f.name: f.default for f in dataclasses.fields(SlotfillOptions)}
    expected = {n: p.default for n, p in params.items()
                if n not in ("instance", "corpus", "confirm", "options")}
    assert fields == expected
    assert "confirm" not in fields


def test_options_equals_kwargs():
    opts = SlotfillOptions(max_candidates=50,
        experimental_oracle_pytest_stub=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    via_options = propose_slotfill_repair(INST, CORPUS, confirm=True,
        options=opts)
    via_kwargs = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_oracle_pytest_stub=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    for key in ("status", "candidates_tried", "oracle_subprocess_launches",
                "oracle_test_executions"):
        assert via_options[key] == via_kwargs[key]
    assert [c["rendered"] for c in via_options["candidate_records"]] == \
        [c["rendered"] for c in via_kwargs["candidate_records"]]
    assert via_options["options"] == opts.to_kwargs()
    assert via_kwargs["options"] is None
    assert via_options["status"] == "verified_proposal"


def test_options_fail_closed():
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            options=SlotfillOptions(), max_candidates=50)
    with pytest.raises(ValueError, match="SlotfillOptions or None"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            options={"max_candidates": 50})  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="unknown SlotfillOptions"):
        SlotfillOptions.from_kwargs(turbo=True)
    with pytest.raises(ValueError, match="unknown SlotfillOptions"):
        SlotfillOptions().replace(turbo=True)
    assert SlotfillOptions.from_kwargs(max_candidates=7).max_candidates == 7
    assert SlotfillOptions().replace(max_candidates=7).max_candidates == 7
    # confirm stays explicit even with options.
    with pytest.raises(PermissionError):
        propose_slotfill_repair(INST, CORPUS, options=SlotfillOptions())
