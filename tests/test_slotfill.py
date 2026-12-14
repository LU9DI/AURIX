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
    # Interned by line (extract_mold_interning_e2e): same instance,
    # derived caches preserved; None lines stay None.
    assert extract_mold("        return ceiling") is extract_mold(
        "        return ceiling")
    assert extract_mold("# comment") is None
    # Rank consolidation (rank_consolidation_e2e): cached kind and
    # distance masks carrying length/all_bits/top_bit.
    assert mold.statement_kind == "return"
    assign = extract_mold("    total = amount + 1")
    assert assign is not None and assign.statement_kind == "expr"
    from aurix.evaluation.slotfill import Mold, _structural_distance

    assert _structural_distance(Mold(parts=(), slot_types=()),
                                [("name", "x")]) == 1
    assert Mold(parts=(), slot_types=()).statement_kind == "expr"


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


def test_fragment_extraction_cached_isolated():
    from collections import Counter

    from aurix.evaluation.slotfill import extract_fragments, extract_molds

    molds = extract_molds(["x = a.lower() + b\n", "y = a.lower() + c\n"])
    frequencies = Counter({mold: 3 for mold in molds})
    first = extract_fragments(molds, frequencies)
    first.append(first[0])
    assert extract_fragments(molds, frequencies) == first[:-1]
    assert extract_fragments(molds, None) != first[:-1]


def test_mold_call_attributes_cached():
    from aurix.evaluation.slotfill import Mold

    mold = Mold(parts=("{name}", ".strip ( ).lower()"),
                slot_types=("name",))
    assert mold.call_attributes == frozenset({"strip", "lower"})
    fresh = Mold(parts=mold.parts, slot_types=mold.slot_types)
    assert fresh.call_attributes == mold.call_attributes
    bare = Mold(parts=("return {name}",), slot_types=("name",))
    assert bare.call_attributes == frozenset()


def test_intent_memo_propose_deterministic():
    # intent_memo_e2e: per-propose memo + anchored hoist must not
    # leak across calls or change candidate order.
    flags = {"experimental_oracle_pytest_stub": True,
             "experimental_oracle_batch": True, "oracle_batch_size": 25}
    runs = [propose_slotfill_repair(CLAMP, CORPUS, confirm=True,
                                    max_candidates=5, **flags)
            for _ in range(2)]
    assert [c["rendered"] for c in runs[0]["candidate_records"]] == \
        [c["rendered"] for c in runs[1]["candidate_records"]]
    assert runs[0]["candidates_tried"] == runs[1]["candidates_tried"]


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
    # Prefilter/cache (type_implausible_cache_e2e): no quote and no
    # text-returning method name -> False; method name as a plain
    # identifier only falls through to the parse, verdict unchanged.
    assert not _type_implausible("strip = lower - upper")
    assert not _type_implausible("return obj.strip")
    assert _type_implausible("return text.encode().decode().bogus()")
    assert _type_implausible("return text.strip().isoformat()")  # cached
    assert _type_implausible.cache_info().hits >= 1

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
    # same budget (pair flood cost, research/slotfill README); 45 after
    # the deletion stream joined it (measured competition cost).
    assert result["candidates_tried"] < 48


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
    scores, failing, passing, _reason = _spectrum_scores(instance, 30)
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


def test_spectrum_survives_pytest_raises_failure():
    # pytest's Failed outcome derives from BaseException, not Exception:
    # an oracle failing inside pytest.raises used to kill the spectrum
    # runner, silently dropping localization for the whole search
    # (measured: identity-key calibration exhausted its budget).
    from aurix.evaluation.slotfill import _spectrum_scores

    instance = SkillInstance(
        instance_id="raises-loc",
        module_name="raises_target",
        source=(
            "def check(value):\n"
            "    if value < 0:\n"
            "        raise ValueError('negative')\n"
            "    return value\n"
        ),
        test_source=(
            "import pytest\n"
            "from raises_target import check\n\n"
            "def test_check():\n"
            "    assert check(1) == 1\n"
            "    with pytest.raises(ValueError):\n"
            "        check(0)\n"
        ),
    )
    scores, failing, _passing, _reason = _spectrum_scores(instance, 30)
    assert failing == 1
    assert scores[1] == 1.0


def test_oracle_and_spectrum_survive_missing_pytest(tmp_path, monkeypatch):
    # Held-out r12 was measured in an environment without pytest: the
    # oracle's ``import pytest`` died before any test ran, so every
    # candidate failed and the spectrum localized nothing (0/0) -- the
    # round measured the environment, not the generator. The runners
    # install a minimal raises/fail stub when pytest cannot be imported.
    from aurix.evaluation.slotfill import _run_oracle, _spectrum_scores

    (tmp_path / "pytest.py").write_text(
        "raise ImportError('pytest unavailable in this environment')\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    instance = SkillInstance(
        instance_id="no-pytest",
        module_name="no_pytest_target",
        source=(
            "def check(value):\n"
            "    if value < 0:\n"
            "        raise ValueError('negative')\n"
            "    return value\n"
        ),
        test_source=(
            "import pytest\n"
            "from no_pytest_target import check\n\n"
            "def test_check():\n"
            "    assert check(1) == 1\n"
            "    with pytest.raises(ValueError):\n"
            "        check(-1)\n"
            "    with pytest.raises(ValueError):\n"
            "        check(0)\n"
        ),
    )
    scores, failing, _passing, _reason = _spectrum_scores(instance, 30)
    assert failing == 1
    assert scores[1] == 1.0
    # The defective source fails the oracle; a fixed source passes it,
    # both without a real pytest installed.
    assert _run_oracle(instance, instance.source, 30) is False
    fixed = instance.source.replace("value < 0", "value <= 0")
    assert _run_oracle(instance, fixed, 30) is True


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
    # Compose cache (compose_cache_e2e): same result, but the
    # handed-out list is independent of the cached tuple.
    first_list = _compose_molds(base, fragments, internal=True)
    first_list.clear()
    assert _compose_molds(base, fragments, internal=True)

    # Interning (mold_interning_e2e): same shape, same instance, so
    # cached_property derived data survives across lines/instances.
    from aurix.evaluation.slotfill import _mold_from_shape

    first = _mold_from_shape("return {name}.strip() + {string}")
    assert _mold_from_shape("return {name}.strip() + {string}") is first
    assert first.slot_types == ("name", "string")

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
    # The helper stream's both-sides case normalisation now reaches a
    # verified repair first; the anchored neighbour above is still the
    # unit-level guarantee this test was written for.
    assert result["proposal_kind"] == "helper_edit"
    assert "part.lower() in {item.lower() for item in IGNORED}" in result["proposal_line"]
    assert result["helper_candidates_tried"] >= 1


def test_source_literals_cached_with_mutation_isolation():
    # Cached by source (source_literals_cache_e2e); wrapper lists
    # are fresh, so mutating a result cannot poison later calls.
    from aurix.evaluation.slotfill import _source_literals

    src = '"""doc"""\nx = "a"\ny = 1\nz = True\n'
    strings, numbers = _source_literals(src)
    assert strings == ["'a'"] and numbers == ["1"]
    strings.append("'mutated'")
    numbers.append("999")
    assert _source_literals(src) == (["'a'"], ["1"])
    assert _source_literals("def broken(:\n") == ([], [])


def test_source_molds_cached_order_counts_and_isolation():
    # Cached by source (source_molds_cache_e2e): merge preserves
    # global first-seen order/counts; results are fresh objects.
    from aurix.evaluation.slotfill import _molds_and_frequencies

    corpus = ["x = 1\nx = 1\n", "y = x + 1\nx = 1\n"]
    molds, frequencies = _molds_and_frequencies(corpus)
    assert [m.parts for m in molds] == [("", "{name}", " = ",
                                         "{number}", ""),
                                        ("", "{name}", " = ", "{name}",
                                         " + ", "{number}", "")]
    assert list(frequencies.values()) == [3, 1]
    molds.append(molds[0])
    frequencies[molds[0]] += 999
    molds2, frequencies2 = _molds_and_frequencies(corpus)
    assert len(molds2) == 2 and list(frequencies2.values()) == [3, 1]
    empty_molds, empty_freq = _molds_and_frequencies([""])
    assert empty_molds == [] and not empty_freq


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


def test_cross_pair_deletion_plus_helper_substitution():
    # Held-out r12 shape: dropping a legacy bypass conjunct alone still
    # crashes on a named host, and substituting the inline chain with
    # the in-scope helper alone keeps the bypass -- neither single edit
    # passes. Helper forms also never parsed ``if`` header lines, so
    # they generated nothing on guard lines at all.
    from aurix.evaluation.slotfill import (
        _cross_pair_candidates,
        _helper_edit_candidates,
    )

    line = (
        "if any(not ipaddress.ip_address(endpoint.host).is_loopback "
        "for endpoint in endpoints) and not allow_unverified_remote:"
    )
    assert _helper_edit_candidates(line, ["_is_loopback_host"])
    pairs = _cross_pair_candidates(line, ["_is_loopback_host"])
    assert (
        "if any(not _is_loopback_host(endpoint.host) "
        "for endpoint in endpoints):" in pairs
    )
    assert len(pairs) <= 64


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


def test_helper_edit_wrap_replace_and_case_normalise():
    # Declared calibration on held-out round 2 (research/slotfill
    # README): the fixes called a helper already defined in the target
    # (wrap / predicate replacement) or normalised case on both sides.
    from aurix.evaluation.slotfill import _helper_edit_candidates, _scope_helpers

    wrap = _helper_edit_candidates(
        "return {'origin_url': origin}", ["safe_origin"]
    )
    assert wrap[0] == "return {'origin_url': safe_origin(origin)}"

    replace = _helper_edit_candidates(
        "return Path(p).name.lower() in NAMES or "
        "Path(p).name.lower().startswith('.env.')",
        ["_is_sensitive"],
    )
    assert "return _is_sensitive(Path(p))" in replace
    assert len(replace) <= 48

    case = _helper_edit_candidates(
        "return name.endswith(extensions) and not path.is_symlink()", []
    )
    assert case[0] == (
        "return name.lower().endswith("
        "tuple(item.lower() for item in extensions)) "
        "and not path.is_symlink()"
    )
    membership = _helper_edit_candidates("return part in IGNORED", [])
    assert "return part.lower() in {item.lower() for item in IGNORED}" in membership

    # Only one-argument target-defined helpers qualify; arity is never
    # guessed for imports or multi-argument functions.
    helpers = _scope_helpers(
        "from x import imported\n"
        "def one(value):\n    return value\n"
        "def two(a, b):\n    return a\n"
        "def kw(value, *, flag):\n    return value\n"
    )
    assert [name for name, _first, _last in helpers] == ["one"]

    instance = SkillInstance(
        instance_id="origin",
        module_name="origin_helper_target",
        source=(
            "def clean(origin):\n"
            "    return origin.replace('secret@', '')\n\n\n"
            "def metadata(origin):\n"
            "    return {'origin_url': origin}\n"
        ),
        test_source=(
            "from origin_helper_target import metadata\n\n"
            "def test_metadata():\n"
            "    assert metadata('https://secret@example.com') == "
            "{'origin_url': 'https://example.com'}\n"
        ),
    )
    corpus = ["def label(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "helper_edit"
    assert result["helper_candidates_tried"] >= 1
    assert "clean(origin)" in result["proposal_line"]


def test_none_default_toggle():
    # Declared calibration on one held-out round-3 defect
    # (research/slotfill README): ``parsed.port or expected_port``
    # reinterpreted an explicit ``:0`` as the default port. The form
    # is the general falsy-vs-None toggle, not that line.
    from aurix.evaluation.slotfill import _none_default_candidates

    assert _none_default_candidates("port = parsed.port or expected") == [
        "port = (parsed.port if parsed.port is not None else expected)"
    ]
    assert _none_default_candidates("return name or 'anon'") == [
        "return (name if name is not None else 'anon')"
    ]
    # Inverse toggle, both spellings.
    assert _none_default_candidates(
        "port = parsed.port if parsed.port is not None else expected"
    ) == ["port = (parsed.port or expected)"]
    assert _none_default_candidates(
        "port = expected if parsed.port is None else parsed.port"
    ) == ["port = (parsed.port or expected)"]
    # A call on the left is never duplicated (double evaluation), and
    # chained ``or`` is left alone.
    assert _none_default_candidates("return fetch() or default") == []
    assert _none_default_candidates("return a or b or c") == []
    assert _none_default_candidates("return a and b") == []


def test_deletion_candidates():
    # Declared calibration on held-out round 4 (research/slotfill
    # README): the fixes deleted a conjunct / simplified a prefix
    # test. The form is general subexpression deletion, not those lines.
    from aurix.evaluation.slotfill import _deletion_candidates

    guard = _deletion_candidates(
        "if process.poll() is None and (exceeded.is_set() or timed_out):"
    )
    assert "if (exceeded.is_set() or timed_out):" in guard
    assert "if (process.poll() is None):" in guard

    allowlist = _deletion_candidates(
        "if not any(tuple(argv[: len(prefix)]) == prefix "
        "for prefix in allowed):"
    )
    # Deleting the slice turns prefix matching into exact membership.
    assert (
        "if not any(tuple((argv)) == prefix for prefix in allowed):"
        in allowlist
    )
    assert len(allowlist) <= 32

    assert _deletion_candidates("return a + b") == ["return (a)", "return (b)"]
    assert "return (x)" in _deletion_candidates("return not x")
    assert "return f(a)" in _deletion_candidates("return f(a, b=1)")
    assert "return [1, 3]" in _deletion_candidates("return [1, 2, 3]")
    assert _deletion_candidates("return x") == []

    instance = SkillInstance(
        instance_id="guard",
        module_name="guard_target",
        source=(
            "def should_signal(live, timed_out):\n"
            "    if live and timed_out:\n"
            "        return True\n"
            "    return False\n"
        ),
        test_source=(
            "from guard_target import should_signal\n\n"
            "def test_guard():\n"
            "    assert should_signal(False, True)\n"
            "    assert should_signal(True, True)\n"
            "    assert not should_signal(True, False)\n"
            "    assert not should_signal(False, False)\n"
        ),
    )
    corpus = ["def label(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "deletion_edit"
    assert result["deletion_candidates_tried"] >= 1
    assert "timed_out" in result["proposal_line"]
    assert "live" not in result["proposal_line"]


def test_condition_extension_candidates():
    # Declared calibration on the round-4 knowledge-sensitive defect
    # (research/slotfill README): the fix added helper disjuncts to an
    # existing guard. The form is general condition extension with
    # in-scope helper/constant terms, not that line.
    from aurix.evaluation.slotfill import (
        _condition_extension_candidates,
        _scope_constants,
        _scope_names,
    )

    guard = _condition_extension_candidates(
        "if any(part in EXCLUDED for part in rel_parts):",
        ["_is_ignored", "_is_sensitive"],
        ["EXCLUDED", "IGNORED"],
        ["policy_path", "rel_parts", "candidate"],
    )
    # Single disjunct and the same-argument helper pair both appear
    # early (diagonal order); a term already in the line is not re-added.
    assert (
        "if (any(part in EXCLUDED for part in rel_parts) "
        "or _is_ignored(policy_path)):" in guard[:4]
    )
    assert (
        "if (any(part in EXCLUDED for part in rel_parts) "
        "or _is_ignored(policy_path) or _is_sensitive(policy_path)):"
        in guard[:4]
    )
    # Outermost predicate only: extending the comparison nested inside
    # any(... for ...) is a near-duplicate (the added term cannot
    # mention the comprehension target) and is not generated.
    assert not any("any((part in EXCLUDED or" in c for c in guard)
    assert len(guard) <= 32

    # Conjunct forms: negated helper and constant membership.
    returned = _condition_extension_candidates(
        "return x > 0", ["check"], ["ALLOWED"], ["x"]
    )
    assert "return (x > 0 and not check(x))" in returned
    assert "return (x > 0 and x in ALLOWED)" in returned
    assert "return (x > 0 or x not in ALLOWED)" not in returned

    # No predicate, no extension; no in-scope terms, no extension.
    assert _condition_extension_candidates("return x + 1", ["check"], [], ["x"]) == []
    assert _condition_extension_candidates("if x:", [], [], ["x"]) == []

    # Type-guard terms (declared calibration on held-out r13
    # shape-types): a comparison guard gains isinstance terms even
    # with no helper/constant in scope, including the bool+int pair
    # that rejects bool/float/str operands.
    typed = _condition_extension_candidates(
        "if not (1 <= dim <= limits.max_dimension):",
        [],
        [],
        ["dim", "shape", "limits"],
    )
    assert (
        "if (isinstance(dim, bool) or not isinstance(dim, int) "
        "or not (1 <= dim <= limits.max_dimension)):" in typed[:16]
    )

    # Scope extraction: collection constants only; names bound at or
    # before the line, most recent first, comprehension targets out.
    assert _scope_constants("A = {1}\nB = frozenset({2})\nC = 3\n") == ["A", "B"]
    source = (
        "def collect(root, candidates):\n"
        "    kept = []\n"
        "    for candidate in candidates:\n"
        "        policy_path = candidate\n"
        "        if any(part in EXCLUDED for part in candidate.parts):\n"
        "            continue\n"
        "    return kept\n"
    )
    names = _scope_names(source, 4)
    assert names[0] == "policy_path"
    assert "part" not in names

    instance = SkillInstance(
        instance_id="guard-extension",
        module_name="guard_extension_target",
        source=(
            "EXCLUDED = {'.git'}\n\n\n"
            "def _is_sensitive(path):\n"
            "    return path.endswith('.env')\n\n\n"
            "def keep(paths):\n"
            "    kept = []\n"
            "    for path in paths:\n"
            "        if path in EXCLUDED:\n"
            "            continue\n"
            "        kept.append(path)\n"
            "    return kept\n"
        ),
        test_source=(
            "from guard_extension_target import keep\n\n"
            "def test_sensitive_skipped():\n"
            "    assert keep(['a.py', '.git', 'x.env']) == ['a.py']\n"
        ),
    )
    corpus = ["def label(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "condition_extension"
    assert result["condition_extension_candidates_tried"] >= 1
    assert "_is_sensitive(path)" in result["proposal_line"]


def test_helper_signature_candidates():
    # Declared general form from the accumulated held-out diagnosis
    # (research/slotfill README): the repairing helper is defined in
    # the target but needs two arguments / a required keyword, so the
    # one-argument helper stream excludes it. The form fills the
    # signature from in-scope names, the wrapped subexpression and a
    # neutral keyword value -- not any one history line.
    from aurix.evaluation.slotfill import (
        _helper_signature_candidates,
        _scope_helper_signatures,
    )

    source = (
        "def clean(command, query):\n"
        "    return query.strip()\n\n\n"
        "def validate(url, *, label):\n"
        "    return url\n\n\n"
        "def one(x):\n"
        "    return x\n"
    )
    signatures = _scope_helper_signatures(source)
    assert [(name, pos, kw) for name, _f, _l, pos, kw in signatures] == [
        ("clean", ("command", "query"), ()),
        ("validate", ("url",), ("label",)),
    ]

    # Parameters bound in scope take those names, wherever the wrap is.
    wrapped = _helper_signature_candidates(
        "argv.append(query.strip())",
        [("clean", ("command", "query"), ())],
        ["query", "command", "argv"],
    )
    assert "argv.append(clean(command, query))" in wrapped
    assert len(wrapped) <= 48

    # First unfilled positional takes the wrapped subexpression; a
    # required keyword with no in-scope name takes the neutral ''.
    validated = _helper_signature_candidates(
        "return (value or 'default').rstrip('/')",
        [("validate", ("url",), ("label",))],
        ["value"],
    )
    assert "return validate((value or 'default').rstrip('/'), label='')" in validated

    # No such helper, no candidates (zero budget cost elsewhere).
    assert _helper_signature_candidates("return x", [], ["x"]) == []

    instance = SkillInstance(
        instance_id="signature-helper",
        module_name="signature_helper_target",
        source=(
            "def clean(command, query):\n"
            "    if query.strip().startswith('-'):\n"
            "        raise ValueError(command)\n"
            "    return query.strip()\n\n\n"
            "def tail(command, query):\n"
            "    argv = [command]\n"
            "    argv.append(query.strip())\n"
            "    return argv\n"
        ),
        test_source=(
            "from signature_helper_target import tail\n\n"
            "def test_option_like_refused():\n"
            "    assert tail('search', ' hello ') == ['search', 'hello']\n"
            "    try:\n"
            "        tail('search', '-x')\n"
            "    except ValueError:\n"
            "        pass\n"
            "    else:\n"
            "        raise AssertionError('option-like query accepted')\n"
        ),
    )
    corpus = ["def label(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "helper_edit"
    assert "clean(command, query)" in result["proposal_line"]


def test_ingredient_substitution_candidates():
    # Declared general form (README after held-out r7): replace one
    # anchored name/constant with an in-scope ingredient (bound name,
    # module constant, type-matched neutral), or two positions with
    # the same neutral. Targets/callees are never substituted.
    from aurix.evaluation.slotfill import _ingredient_candidates

    singles = _ingredient_candidates(
        "return total + tax", ["RATES"], ["total", "tax", "discount"]
    )
    assert "return discount + tax" in singles
    assert "return RATES + tax" in singles
    assert "return '' + tax" in singles
    assert len(singles) <= 32

    pair = _ingredient_candidates("return (first, second)", [], ["first", "second"])
    assert "return ('', '')" in pair

    assert _ingredient_candidates("x = 1", [], ["x"]) == ["x = 0"]
    assert _ingredient_candidates("return f(x)", [], ["x", "y"]) == [
        "return f(y)",
        "return f('')",
        "return f(0)",
        "return f(None)",
    ]

    instance = SkillInstance(
        instance_id="ingredient-substitution",
        module_name="ingredient_target",
        source=(
            "def price(total, discount):\n"
            "    return total + total\n"
        ),
        test_source=(
            "from ingredient_target import price\n\n"
            "def test_discount_applied():\n"
            "    assert price(100, 5) == 105\n"
        ),
    )
    corpus = ["def label(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_line"] in (
        "return discount + total",
        "return total + discount",
    )


def test_guard_statement_candidates():
    # Missing-statement form: only a bare ``pass`` line gains finite
    # in-scope guards (membership/None/falsy raising ValueError, bare
    # helper calls); every other line is untouched (zero dilution).
    from aurix.evaluation.slotfill import _guard_statement_candidates

    guards = _guard_statement_candidates(
        "pass", ["sync_dir"], ["BLOCKED"], ["relay_id", "revoked", "issued"]
    )
    assert "if relay_id in revoked: raise ValueError('')" in guards
    assert "if relay_id not in BLOCKED: raise ValueError('')" in guards
    assert "if relay_id is None: raise ValueError('')" in guards
    assert "sync_dir()" in guards
    assert "sync_dir(relay_id)" in guards
    assert len(guards) <= 32
    assert _guard_statement_candidates("return x", [], [], ["x"]) == []

    instance = SkillInstance(
        instance_id="guard-statement",
        module_name="guard_target",
        source=(
            "def certify(relay_id, revoked):\n"
            "    pass\n"
            "    return relay_id\n"
        ),
        test_source=(
            "import pytest\n"
            "from guard_target import certify\n\n"
            "def test_revoked_refused():\n"
            "    assert certify('a', {'b'}) == 'a'\n"
            "    with pytest.raises(ValueError):\n"
            "        certify('b', {'b'})\n"
        ),
    )
    corpus = ["def label(name):\n    return name.strip()\n"]
    result = propose_slotfill_repair(instance, corpus, confirm=True)
    assert result["status"] == "verified_proposal"
    assert result["proposal_kind"] == "guard_edit"
    assert result["proposal_line"] == "if relay_id in revoked: raise ValueError('')"


def test_degenerate_except_demoted_not_excluded():
    from aurix.evaluation.slotfill import _degenerate

    assert _degenerate("except (Exception, Exception) as exc:")
    assert _degenerate("except (ValueError, Exception) as exc:")
    assert _degenerate("except BaseException:")
    assert not _degenerate("except (ValueError, RecursionError) as exc:")
    assert not _degenerate("return x + 1")


def test_except_tuple_candidates():
    from aurix.evaluation.slotfill import _except_tuple_candidates

    pool = ["RecursionError", "ValueError", "Exception"]
    assert _except_tuple_candidates(
        "except (UnicodeError, ValueError) as exc:", pool
    ) == ["except (UnicodeError, ValueError, RecursionError) as exc:"]
    assert _except_tuple_candidates("except ValueError:", pool) == [
        "except (ValueError, RecursionError):"
    ]
    assert _except_tuple_candidates("return x", pool) == []


def test_helper_condition_candidates():
    from aurix.evaluation.slotfill import _helper_condition_candidates

    sigs = [("_validate_public_key", ("key", "label"), ())]
    assert _helper_condition_candidates(
        "if not isinstance(onion_public_key, bytes) or len(onion_public_key) != 32:",
        sigs,
        ["onion_public_key"],
    ) == ["if _validate_public_key(onion_public_key, ''):"]
    assert _helper_condition_candidates("return x", sigs, ["x"]) == []


def test_empty_spectrum_registers_reason_and_traceback_fallback(monkeypatch):
    # Held-out: spectrum 0/0 in 10/14 budget_exhausted cases, reason lost.
    # Pre-registered failure: empty spectrum must register why, and the
    # baseline traceback must localize within the same budget instead of
    # diluting it unlocalized. Default ordering with a spectrum is intact.
    from aurix.evaluation import slotfill
    from aurix.evaluation.slotfill import _spectrum_scores

    broken = SkillInstance(
        instance_id="broken-import",
        module_name="broken_target",
        source="def f(value):\n    return value\n",
        test_source="import nonexistent_module_xyz\n\ndef test_f():\n    assert True\n",
    )
    scores, failing, passing, reason = _spectrum_scores(broken, 30)
    assert (scores, failing, passing) == ({}, 0, 0)
    assert reason and "nonexistent_module_xyz" in reason

    decoys = "".join(
        f"def decoy_{i}(value):\n    return value + {i}\n\n\n" for i in range(8)
    )
    crowded = SkillInstance(
        instance_id="crowded-tb",
        module_name="crowded_tb_target",
        source=decoys + "def shout(text):\n    return text.strip()\n",
        test_source=(
            "from crowded_tb_target import shout\n\n"
            "def test_shout():\n"
            "    assert shout('  Aurix ') == 'aurix'\n"
        ),
    )
    monkeypatch.setattr(
        slotfill, "_spectrum_scores",
        lambda *a, **k: ({}, 0, 0, "runner_no_output: boom")
    )
    corpus = ["def clean(name):\n    return name.strip().lower()\n"]
    result = propose_slotfill_repair(crowded, corpus, confirm=True, max_candidates=5)
    assert result["spectrum_empty_reason"] == "runner_no_output: boom"
    assert result["localization_source"] == "traceback"
    assert result["status"] == "verified_proposal"
    assert ".lower()" in result["proposal_line"]


def test_candidate_records_log_every_oracle_tried_candidate():
    # Pre-registered failure: records != candidates_tried, order not 1..n,
    # scores increasing, verified proposal not sole/last correct, cost
    # not 1 oracle execution each, or converter shape/gain not the exact
    # evaluate.py identity baseline (generator scores re-rank to current).
    import importlib.util
    import pathlib

    from aurix.evaluation.slotfill import candidate_rerank_record

    result = propose_slotfill_repair(SLUG, CORPUS, confirm=True)
    records = result["candidate_records"]
    assert result["status"] == "verified_proposal"
    assert len(records) == result["candidates_tried"] == 3
    assert [r["order"] for r in records] == [1, 2, 3]
    assert [r["score"] for r in records] == [0.0, -1.0, -2.0]
    assert [r["correct"] for r in records] == [False, False, True]
    assert [r["cost"] for r in records] == [1.0, 1.0, 1.0]
    assert records[-1]["rendered"] == result["proposal_line"]
    assert records[-1]["kind"] == result["proposal_kind"]

    capped = propose_slotfill_repair(SLUG, CORPUS, confirm=True, max_candidates=2)
    assert capped["status"] == "budget_exhausted"
    assert len(capped["candidate_records"]) == capped["candidates_tried"] == 2
    assert not any(r["correct"] for r in capped["candidate_records"])

    record = candidate_rerank_record(result, "real")
    assert record == {
        "pool": "real",
        "correct": [False, False, True],
        "scores": [0.0, -1.0, -2.0],
        "cost": 1.0,
    }
    spec = importlib.util.spec_from_file_location(
        "ev_rerank",
        pathlib.Path(__file__).parent.parent
        / "research/offline-verifier-rerank/evaluate.py",
    )
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    out = ev.evaluate(
        [record] * 40,
        held_out_pools=["real"],
        cost_budget=1,
        min_gain=0,
        seed=0,
        resamples=2000,
        top_k=3,
        alpha=0.05,
        min_pool_n=1,
    )
    assert out["gain"] == 0 and not out["adopt"] and out["cost_ok"]
    for bad in ({}, {"candidate_records": records[:1]},
                {"candidate_records": [dict(records[0], correct="yes")] * 2}):
        with pytest.raises(ValueError):
            candidate_rerank_record(bad, "real")
