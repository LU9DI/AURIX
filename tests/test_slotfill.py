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
    # Either chain order is a verified repair; composition may reach
    # lower().strip() before the single strip().lower() mold.
    assert ".strip()" in result["proposal_line"]
    assert ".lower()" in result["proposal_line"]
    assert ".replace(' ', '-')" in result["proposal_line"]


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


def test_real_corpus_shape_search_reaches_defective_line_within_budget():
    # Regression for the measured real-corpus failure (research/slotfill):
    # many plausible `return` molds must not let the first, already-correct
    # return line exhaust the candidate budget before the defective line is
    # searched. Best molds are tried across lines before worse molds.
    junk = "\n".join(
        f"def helper_{i}(item):\n    return item.attribute_{i}()\n" for i in range(60)
    )
    corpus = [junk, CORPUS[0]]
    result = propose_slotfill_repair(CLAMP, corpus, confirm=True, max_candidates=300)
    assert result["status"] == "verified_proposal"
    assert result["proposal_line"] == "return high"
    assert result["candidates_tried"] < 50


def test_recall_values_prioritise_target_scope_and_frequent_literals():
    from aurix.evaluation.slotfill import _recall_values

    corpus = [
        "x = 'a very long rare string literal that sorts early'\n" * 1
        + "y = '-'\n" * 5
        + "z = 'another rare literal'\n"
    ]
    values = _recall_values(SLUG.source, corpus)
    # Target literals first, then frequent corpus literals: '-' must survive
    # the bounded pool instead of being crowded out alphabetically.
    assert values["string"][:2] == ["' '", "'_'"]
    assert "'-'" in values["string"]
    # Parameters (scope) before the defined function name.
    assert values["name"][0] == "text"
    clamp_values = _recall_values(CLAMP.source, corpus)
    assert clamp_values["name"][:3] == ["value", "low", "high"]


def test_syntactically_invalid_candidates_do_not_consume_oracle_budget():
    fragments = "\n".join(
        f"def frag_{i}(item):\n    return item.method_{i}(\n        item)\n"
        for i in range(40)
    )
    result = propose_slotfill_repair(
        CLAMP, [fragments, CORPUS[0]], confirm=True, max_candidates=300
    )
    assert result["status"] == "verified_proposal"
    assert result["candidates_skipped_invalid"] > 0


def test_structural_similarity_ranks_same_shape_mold_first():
    # `return a - b` defective: the same-shape mold `return {name} + {name}`
    # (one operator substitution) must outrank the many molds that merely
    # share the literal `-` token but have a different structure.
    calculator = SkillInstance(
        instance_id="calculator",
        module_name="calculator",
        source='def add(a, b):\n    """Return the sum."""\n    return a - b\n',
        test_source="from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
    )
    junk = "\n".join(
        f"def diff_{i}(x, y, z):\n    return x.method_{i}(y) - z\n" for i in range(40)
    )
    corpus = [junk, "def combine(left, right):\n    return left + right\n"]
    result = propose_slotfill_repair(calculator, corpus, confirm=True, max_candidates=300)
    assert result["status"] == "verified_proposal"
    assert result["proposal_line"] == "return a + b"
    assert result["candidates_tried"] < 50


def test_two_mold_composition_inserts_missing_chain_call():
    # No single corpus mold can fix the slug: the corpus has the
    # strip/replace chain and, separately, a `.lower()` call, but never the
    # composed chain. Composition must splice the donor fragment into the
    # existing chain behind the same verifier (research/slotfill next step).
    slug = SkillInstance(
        instance_id="slug",
        module_name="slug",
        source=SLUG.source,
        test_source=(
            "from slug import slugify\n\n"
            "def test_slug():\n"
            "    assert slugify('Hello World') == 'hello-world'\n"
            "    assert slugify('  Aurix Agent  ') == 'aurix-agent'\n"
        ),
    )
    corpus = [
        "def clean(name):\n    return name.strip().replace(' ', '_')\n",
        "def shout(name):\n    return name.lower()\n",
        "separator = '-'\n",
    ]
    result = propose_slotfill_repair(slug, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "composed_molds"
    assert ".lower()" in result["proposal_line"]
    assert ".strip()" in result["proposal_line"]


def test_two_mold_composition_appends_missing_binary_operator():
    # `return {name} + {name}` is absent; the corpus only has the bare
    # `return {name}` base and a `+ {name}` tail in an assignment mold.
    calculator = SkillInstance(
        instance_id="calculator",
        module_name="calculator",
        source='def add(a, b):\n    """Return the sum."""\n    return a - b\n',
        test_source="from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
    )
    corpus = [
        "def identity(value):\n    return value\n",
        "def total(left, right):\n    combined = left + right\n    return combined\n",
    ]
    result = propose_slotfill_repair(calculator, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "composed_molds"
    assert result["proposal_line"] == "return a + b"


def test_fragment_extraction_from_molds():
    from aurix.evaluation.slotfill import extract_fragments, extract_molds

    fragments = extract_fragments(
        extract_molds(
            [
                "def f(name, left, right):\n"
                "    total = left + right\n"
                "    return name.strip().lower().replace(' ', '-')\n"
            ]
        )
    )
    shapes = {fragment.shape for fragment in fragments}
    assert ".lower()" in shapes
    assert ".replace({string}, {string})" in shapes
    assert " + {name}" in shapes


def test_recall_values_reserve_room_for_single_character_literals():
    from aurix.evaluation.slotfill import _recall_values

    # Frequent long literals must not crowd every transferable
    # single-character separator out of the bounded pool.
    corpus = [
        "".join(f"value_{i} = 'frequent-long-literal-{i}'\n" * 20 for i in range(12))
        + "separator = '-'\n"
    ]
    values = _recall_values(SLUG.source, corpus)
    assert values["string"][:2] == ["' '", "'_'"]
    assert "'-'" in values["string"]
    assert len(values["string"]) <= 12 + 4  # reserve extends, never displaces


def test_composition_uses_docstring_intent_to_rank_donor_fragments():
    # The docstring is the specification: when it names the missing
    # operation ("lowercase"), that donor fragment is tried before the
    # many structurally equivalent junk chain calls in the corpus.
    junk = "\n".join(
        f"def junk_{i}(item):\n    return item.method_{i}()\n" * 5
        for i in range(40)
    )
    corpus = [
        junk,
        "def clean(name):\n    return name.strip().replace(' ', '_')\n",
        "def shout(name):\n    return name.lower()\n",
        "separator = '-'\n",
    ]
    slug = SkillInstance(
        instance_id="slug",
        module_name="slug",
        source=SLUG.source,
        test_source=(
            "from slug import slugify\n\n"
            "def test_slug():\n"
            "    assert slugify('Hello World') == 'hello-world'\n"
            "    assert slugify('  Aurix Agent  ') == 'aurix-agent'\n"
        ),
    )
    result = propose_slotfill_repair(slug, corpus, confirm=True, max_candidates=100)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "composed_molds"
    assert ".lower()" in result["proposal_line"]
    assert result["candidates_tried"] < 50

    # Without a docstring naming the operation, composition still works on
    # a small corpus; intent only reorders, it is not required.
    undocumented = SkillInstance(
        instance_id="slug",
        module_name="slug",
        source='def slugify(text):\n    return text.strip().replace(" ", "_")\n',
        test_source=slug.test_source,
    )
    result = propose_slotfill_repair(undocumented, corpus[1:], confirm=True)
    assert result["status"] == "verified_proposal"
    assert ".lower()" in result["proposal_line"]


def test_type_implausible_candidates_are_demoted_not_excluded():
    # Measured real-corpus flood (research/slotfill, corpus 200): composed
    # binary-operator tails on a str-returning chain (`...replace(...) / 'x'`,
    # `... - name`) and non-str attributes on a str result
    # (`text.strip().isoformat()`) consumed most of the budget before the
    # verified candidate. Such candidates are statically implausible for a
    # builtin str value, so they rank after every plausible candidate; they
    # are demoted, never excluded (a custom class could still define them).
    from aurix.evaluation.slotfill import _type_implausible

    assert _type_implausible("return text.strip().isoformat()")
    assert _type_implausible("return text.strip().replace(' ', '-') / 'x'")
    assert _type_implausible("return text.lower() - text")
    assert _type_implausible("return 'x'.upper() * 'y'")
    assert not _type_implausible("return text.strip().lower().replace(' ', '-')")
    assert not _type_implausible("return text.strip() + text")
    assert not _type_implausible("return text.strip() * 2")
    assert not _type_implausible("return a - b")
    assert not _type_implausible("return text.isoformat()")

    slug = SkillInstance(
        instance_id="slug",
        module_name="slug",
        source=SLUG.source,
        test_source=(
            "from slug import slugify\n\n"
            "def test_slug():\n"
            "    assert slugify('Hello World') == 'hello-world'\n"
            "    assert slugify('  Aurix Agent  ') == 'aurix-agent'\n"
        ),
    )
    operators = "\n".join(
        f"def op_{i}(left, right):\n    return left {op} right\n"
        for i, op in enumerate(["/", "-", "//", "%", "*", "+"] * 4)
    )
    literals = "\n".join(f"value_{i} = 'literal-{i}'\n" for i in range(12))
    corpus = [
        operators,
        literals,
        "def clean(name):\n    return name.strip().replace(' ', '_')\n",
        "def shout(name):\n    return name.lower()\n",
        "def stamp(when):\n    return when.isoformat()\n",
        "separator = '-'\n",
    ]
    result = propose_slotfill_repair(slug, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert ".lower()" in result["proposal_line"]
    # 48 before demotion, 37 after; 41 after anchored pairs joined the
    # same budget (pair flood cost, research/slotfill README).
    assert result["candidates_tried"] < 44


def test_equivalent_candidates_are_deduplicated_before_oracle_budget():
    # Measured real-corpus flood (research/slotfill): the same repair is
    # reached through several molds/fragments -- lower().strip().replace(),
    # strip().lower().replace() and strip().replace().lower() are one
    # candidate, as are identity tails and a quote-style copy of the
    # already-failing original line. Canonical duplicates must be skipped
    # without consuming oracle budget.
    from aurix.evaluation.slotfill import _canonical_line_key

    key = _canonical_line_key("return text.lower().strip().replace(' ', '-')")
    assert key == _canonical_line_key("return text.strip().lower().replace(' ', '-')")
    assert key == _canonical_line_key("return text.strip().replace(' ', '-').lower()")
    assert key != _canonical_line_key("return text.strip().replace(' ', '_').lower()")
    # Case does not move across a replace whose literals are not
    # case-invariant, and + 0 is not an identity (it raises for str).
    assert _canonical_line_key("return text.replace('A', 'B').lower()") != (
        _canonical_line_key("return text.lower().replace('A', 'B')")
    )
    assert _canonical_line_key("return a + 0") != _canonical_line_key("return a")
    assert _canonical_line_key("return text.strip().replace(' ', ' ')") == (
        _canonical_line_key("return text.strip()")
    )
    assert _canonical_line_key("return a * 1") == _canonical_line_key("return a")
    assert _canonical_line_key('return text.strip().replace(" ", "_")') == (
        _canonical_line_key("return text.strip().replace(' ', '_')")
    )

    slug = SkillInstance(
        instance_id="slug",
        module_name="slug",
        source=SLUG.source,
        test_source=(
            "from slug import slugify\n\n"
            "def test_slug():\n"
            "    assert slugify('Hello World') == 'hello-world'\n"
            "    assert slugify('  Aurix Agent  ') == 'aurix-agent'\n"
        ),
    )
    corpus = [
        "def clean(name):\n    return name.strip().replace(' ', '_')\n",
        "def shout(name):\n    return name.lower()\n",
        "def twice(name):\n    return name.strip().lower().replace(' ', '_')\n",
        "separator = '-'\n",
    ]
    result = propose_slotfill_repair(slug, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert ".lower()" in result["proposal_line"]
    assert result["candidates_skipped_equivalent"] > 0
def test_set_literal_mold_is_not_mistaken_for_a_slot():
    # Regression (found by the real-history measurement): a corpus line
    # starting with "{" produced a literal part "{" that instantiation
    # treated as a slot, crashing with IndexError.
    corpus = [
        "ALLOWED = {'.git', '.venv'}\n",
        "def cap(amount, ceiling):\n    if amount > ceiling:\n"
        "        return ceiling\n    return amount\n",
    ]
    result = propose_slotfill_repair(CLAMP, corpus, confirm=True)
    assert result["status"] in {"verified_proposal", "budget_exhausted"}


def test_spectrum_localization_scores_and_search_order():
    # Real-history bottleneck (research/slotfill): without localization the
    # budget is diluted across every eligible line. The spectrum of the
    # baseline tests must score the line a failing test covers above lines
    # only a passing test covers, and leave uncovered lines unscored.
    from aurix.evaluation.slotfill import _spectrum_scores

    instance = SkillInstance(
        instance_id="loc",
        module_name="loc_target",
        source=(
            "def shout(text):\n"
            "    return text.strip()\n"
            "\n"
            "\n"
            "def helper(value):\n"
            "    return value + 1\n"
            "\n"
            "\n"
            "def unused(value):\n"
            "    return value + 2\n"
        ),
        test_source=(
            "from loc_target import helper, shout\n\n"
            "def test_shout():\n"
            "    assert shout('  Aurix ') == 'aurix'\n\n"
            "def test_helper():\n"
            "    assert helper(1) == 2\n"
        ),
    )
    scores, failing, passing = _spectrum_scores(instance, 30)
    assert (failing, passing) == (1, 1)
    assert scores[1] == 1.0  # defective return, only the failing test covers it
    assert scores.get(5, 0.0) == 0.0  # only the passing test covers it
    assert 8 not in scores  # never executed

    # Search order: many uncovered decoy return lines before the defective
    # one must not consume a small budget before it is reached.
    decoys = "".join(
        f"def decoy_{i}(value):\n    return value + {i}\n\n\n" for i in range(8)
    )
    crowded = SkillInstance(
        instance_id="crowded",
        module_name="crowded_target",
        source=decoys + "def shout(text):\n    return text.strip()\n",
        test_source=(
            "from crowded_target import shout\n\n"
            "def test_shout():\n"
            "    assert shout('  Aurix ') == 'aurix'\n"
        ),
    )
    corpus = ["def clean(name):\n    return name.strip().lower()\n"]
    result = propose_slotfill_repair(
        crowded, corpus, confirm=True, max_candidates=5
    )
    assert result["status"] == "verified_proposal"
    assert ".lower()" in result["proposal_line"]
    assert result["spectrum_failing_tests"] == 1
    assert result["localized_lines"] >= 1


def test_internal_composition_and_anchored_insertion_in_comprehension():
    # Measured real-history generation bottleneck (research/slotfill):
    # the fix inserts `.lower()` after a name inside a comprehension,
    # where chain-only composition could not express it, and mold
    # instantiation re-rolls every slot so the original values are
    # unreachable within the combination cap. Composition must splice
    # after an internal {name} slot, and the anchored one-edit neighbour
    # must preserve the rest of the line verbatim.
    from aurix.evaluation.slotfill import (
        _anchored_candidates,
        _compose_molds,
        extract_fragments,
    )

    base = extract_mold("    return any(part in IGNORED for part in path.parts)")
    assert base is not None
    fragments = extract_fragments(
        extract_molds(["def clean(name):\n    return name.lower()\n"])
    )
    shapes = {"".join(mold.parts) for mold, _ in _compose_molds(base, fragments, internal=True)}
    assert "return {name}({name}.lower() in {name} for {name} in {name}.parts)" in shapes

    anchored = _anchored_candidates(
        "    return any(part in IGNORED for part in path.parts)", fragments, []
    )
    assert anchored[0] == "return any(part.lower() in IGNORED for part in path.parts)"
    # No insertion after the callee `any`, the for-target, or attributes.
    assert not any("any.lower()" in candidate for candidate in anchored)
    assert not any("for part.lower()" in candidate for candidate in anchored)

    instance = SkillInstance(
        instance_id="ignored",
        module_name="ignored_target",
        source=(
            "IGNORED = {'.git', 'node_modules'}\n\n\n"
            "def is_ignored(parts):\n"
            "    return any(part in IGNORED for part in parts)\n"
        ),
        test_source=(
            "from ignored_target import is_ignored\n\n"
            "def test_ignored():\n"
            "    assert is_ignored(['.GIT', 'config'])\n"
            "    assert is_ignored(['Node_Modules', 'pkg'])\n"
            "    assert not is_ignored(['src', 'main.py'])\n"
        ),
    )
    corpus = ["def clean(name):\n    return name.lower()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "anchored_edit"
    assert "part.lower() in IGNORED" in result["proposal_line"]
    assert result["anchored_candidates_tried"] >= 1


def test_test_assert_literal_recall_and_anchored_substitution():
    # The needed literal exists only in the failing test's assert (the
    # measured snapshot_name failure): assert literals are recalled with
    # a bounded beyond-cap reserve even when the target's own literals fill
    # the pool, the measured head ordering is preserved, and the
    # anchored substitution reaches it as a one-edit neighbour.
    from aurix.evaluation.slotfill import _assert_literals, _recall_values

    strings, numbers = _assert_literals(
        "def test_x():\n"
        "    fake = 'not-recalled'\n"
        "    assert result.get('snapshot_name') == 'repo'\n"
        "    assert result['count'] == 3\n"
    )
    assert strings == ["'snapshot_name'", "'repo'", "'count'"]
    assert numbers == ["3"]

    own = "\n".join(f"value_{i} = 'own-{i}'" for i in range(14)) + "\n"
    values = _recall_values(
        own, ["x = '-'\n"], "def test_x():\n    assert d['snapshot_name']\n"
    )
    assert values["string"][0] == "'own-0'"  # head ordering preserved
    assert "'snapshot_name'" in values["string"]  # reserve guarantees a slot
    assert len(values["string"]) <= 12 + 4  # reserve extends, never displaces

    instance = SkillInstance(
        instance_id="metadata",
        module_name="metadata_target",
        source=(
            "def metadata(name):\n"
            "    return {'snapshot_path': name, 'origin': 'local'}\n"
        ),
        test_source=(
            "from metadata_target import metadata\n\n"
            "def test_metadata():\n"
            "    result = metadata('repo')\n"
            "    assert result.get('snapshot_name') == 'repo'\n"
            "    assert 'snapshot_path' not in result\n"
        ),
    )
    corpus = ["def clean(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "anchored_edit"
    assert "'snapshot_name': name" in result["proposal_line"]


def test_anchored_swap_neighbours_boolean_and_comparison():
    # Measured real-history bottleneck (research/slotfill): the hunks fix
    # is a boolean-literal swap (check=False -> True) that mold ranking
    # never reached in 300 among the localized lines. Anchored one-edit
    # neighbours must include boolean flips and comparison complements,
    # preserving every other token -- and must never rewrite the inside
    # of a string literal that merely contains those characters.
    from aurix.evaluation.slotfill import _anchored_candidates

    anchored = _anchored_candidates(
        "    out = run(cmd, check=False).stdout", [], []
    )
    assert anchored[0] == "out = run(cmd, check=True).stdout"

    anchored = _anchored_candidates("    if count < limit:", [], [])
    assert "if count >= limit:" in anchored
    assert "if count <= limit:" in anchored  # boundary (off-by-one) neighbour

    anchored = _anchored_candidates("    return label == 'True < False'", [], [])
    assert "return label != 'True < False'" in anchored
    assert not any("'False" in candidate for candidate in anchored)
    assert not any("True >" in candidate for candidate in anchored)

    instance = SkillInstance(
        instance_id="loud",
        module_name="loud_target",
        source=(
            "def run(check=False):\n"
            "    return check\n\n\n"
            "def fetch():\n"
            "    return run(check=False)\n"
        ),
        test_source=(
            "from loud_target import fetch\n\n"
            "def test_fetch_fails_loudly():\n"
            "    assert fetch() is True\n"
        ),
    )
    corpus = ["def clean(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "anchored_edit"
    assert "check=True" in result["proposal_line"]


def test_anchored_pair_two_coordinated_edits():
    # Measured real-history bottleneck (research/slotfill): the
    # snapshot_name fix needs two coordinated edits on one line (dict key
    # 'snapshot_path' -> 'snapshot_name' AND str(root) -> root.name), so
    # no one-edit neighbour can pass. Pairs of non-overlapping anchored
    # edits must compose, including a bare attribute-access insertion
    # (.name, no call), which was not an anchored neighbour at all.
    from aurix.evaluation.slotfill import (
        _anchored_pair_candidates,
        extract_fragments,
        extract_molds,
    )

    fragments = extract_fragments(
        extract_molds(
            [
                "label = root.name\n",
                "up = root.parent\n",
                "clean = text.strip()\n",
            ]
        )
    )
    assert any(
        fragment.shape == ".name" and fragment.kind == "attribute_access"
        for fragment in fragments
    )
    pairs = _anchored_pair_candidates(
        '        "snapshot_path": str(root),',
        fragments,
        ["'snapshot_name'", "'repo'"],
    )
    assert pairs[0] == "'snapshot_name': str(root.name),"
    # Overlapping edits never compose: two substitutions of the same
    # literal span are not a pair.
    assert not any(
        pair.count("snapshot_name") and "'repo'" in pair.split(":")[0]
        for pair in pairs
    )
    assert len(pairs) <= 64
    # Two assert-literal substitutions never pair: that combination
    # memorizes the oracle input/output instead of repairing.
    memorized = _anchored_pair_candidates(
        'return text.strip().replace(" ", "_")',
        fragments,
        ["'Hello World'", "'hello-world'"],
    )
    assert "return text.strip().replace('Hello World', 'hello-world')" not in memorized

    instance = SkillInstance(
        instance_id="snapshot-pair",
        module_name="snapshot_pair_target",
        source=(
            "from pathlib import Path\n\n\n"
            "def metadata(root):\n"
            "    return {'snapshot_path': str(root), 'origin': 'local'}\n"
        ),
        test_source=(
            "from pathlib import Path\n"
            "from snapshot_pair_target import metadata\n\n"
            "def test_metadata():\n"
            "    result = metadata(Path('/tmp/secret-place/repo'))\n"
            "    assert result.get('snapshot_name') == 'repo'\n"
            "    assert 'snapshot_path' not in result\n"
            "    assert '/tmp/secret-place' not in str(result)\n"
        ),
    )
    corpus = [
        "def label(root):\n    return root.name\n",
        "def clean(name):\n    return name.strip()\n",
    ]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "anchored_pair"
    assert "'snapshot_name': str(root.name)" in result["proposal_line"]
    assert result["anchored_pair_candidates_tried"] >= 1


def test_anchored_literal_edits_escape_number_and_element():
    # Declared calibration on the three held-out history defects
    # (research/slotfill README): missing list element from an assert
    # literal, escaped-vs-real newline, numeric cap from an assert.
    from aurix.evaluation.slotfill import _literal_edit_candidates

    element = _literal_edit_candidates(
        'cmd = ["git", "-C", repo, "log", "--no-merges"]',
        ["'git'", "'-C'", "'repo'", "'log'", "'-p'"],
        [],
    )
    assert 'cmd = ["git", "-C", repo, "log", \'-p\', "--no-merges"]' in element
    assert not any(element.count("'git'") for element in element)  # present: skipped

    escape = _literal_edit_candidates(
        'stream.write(json.dumps(row) + "\\\\n")', [], []
    )
    assert escape == ["stream.write(json.dumps(row) + '\\n')"]

    number = _literal_edit_candidates(
        "limit = max(1, min(int(limit), 100))", [], ["10", "500", "999"]
    )
    assert "limit = max(1, min(int(limit), 500))" in number
    assert len(number) <= 32
