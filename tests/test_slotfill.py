"""Mold/slot generation behind the verifier (backlog step 4)."""

import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import extract_mold, extract_molds, propose_slotfill_repair

CLAMP = SkillInstance(
    instance_id="clamp",
    module_name="clamp",
    source=(
        'def clamp(value, low, high):\n'
        '    """Return value bounded to the inclusive [low, high] range."""\n'
        "    if value < low:\n        return low\n"
        "    if value > high:\n        return low\n"
        "    return value\n"
    ),
    test_source=(
        "from clamp import clamp\n\n"
        "def test_clamp():\n"
        "    assert clamp(5, 1, 10) == 5\n"
        "    assert clamp(0, 1, 10) == 1\n"
        "    assert clamp(99, 1, 10) == 10\n"
    ),
)
SLUG = SkillInstance(
    instance_id="slug",
    module_name="slug",
    source=(
        'def slugify(text):\n'
        '    """Return a lowercase, hyphen-separated slug for text."""\n'
        '    return text.strip().replace(" ", "_")\n'
    ),
    test_source=(
        "from slug import slugify\n\n"
        "def test_slug():\n    assert slugify('Hello World') == 'hello-world'\n"
    ),
)
CORPUS = [
    "def cap(amount, ceiling):\n    if amount > ceiling:\n        return ceiling\n"
    "    return amount\n",
    'def normalise(name):\n    return name.strip().lower().replace(" ", "-")\n',
]


def test_mold_extraction_slots_and_keywords():
    mold = extract_mold("        return ceiling")
    assert mold is not None
    assert mold.parts == ("return ", "{name}", "")
    assert mold.slot_types == ("name",)
    mold = extract_mold('    return name.strip().lower().replace(" ", "-")')
    assert mold is not None
    # Attribute names (strip/lower/replace) stay literal in the mold.
    assert mold.slot_types == ("name", "string", "string")
    assert extract_mold("# comment") is None
    assert extract_mold("    pass") is None  # keyword only, no slot
    assert extract_molds(CORPUS) == extract_molds(CORPUS)  # deterministic


def test_verified_proposal_only_after_oracle_passes():
    result = propose_slotfill_repair(CLAMP, CORPUS, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["baseline_passed"] is False
    assert result["proposal_line"] == "return high"
    assert "return high" in result["proposal"]
    assert result["candidates_tried"] >= 1

    result = propose_slotfill_repair(SLUG, CORPUS, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_line"] == "return text.strip().lower().replace(' ', '-')"


def test_no_proposal_without_verification_and_no_search_when_passing():
    # Corpus with no mold that can fix the slug: nothing is proposed.
    result = propose_slotfill_repair(SLUG, ["def f(x):\n    return x + 1\n"], confirm=True)
    assert result["status"] in {"no_verified_candidate", "budget_exhausted"}
    assert result["proposal"] is None

    passing = SkillInstance(
        instance_id="ok",
        module_name="ok",
        source='def ok(a):\n    """Identity."""\n    return a\n',
        test_source="from ok import ok\n\ndef test_ok():\n    assert ok(3) == 3\n",
    )
    result = propose_slotfill_repair(passing, CORPUS, confirm=True)
    assert result["status"] == "already_passing"
    assert result["candidates_tried"] == 0


def test_confirmation_and_budget_validation():
    with pytest.raises(PermissionError):
        propose_slotfill_repair(CLAMP, CORPUS)
    with pytest.raises(ValueError, match="non-empty corpus"):
        propose_slotfill_repair(CLAMP, [], confirm=True)
    with pytest.raises(ValueError, match="max_candidates"):
        propose_slotfill_repair(CLAMP, CORPUS, confirm=True, max_candidates=0)
    result = propose_slotfill_repair(CLAMP, CORPUS, confirm=True, max_candidates=1)
    assert result["candidates_tried"] <= 1


def test_corpus_from_workspace_excludes_target_and_sensitive(tmp_path):
    from aurix.evaluation.slotfill import corpus_from_workspace

    (tmp_path / "target.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "other.py").write_text("def g():\n    return 2\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("return 3\n", encoding="utf-8")
    corpus = corpus_from_workspace(tmp_path, exclude=["target.py"])
    assert corpus == ["def g():\n    return 2\n"]
