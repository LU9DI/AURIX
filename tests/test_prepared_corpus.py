"""Corpus preparado: igualdade, reuso sem mutacao, fail-closed."""
import dataclasses
import pickle

import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import (
    extract_mold,
    extract_molds,
    prepare_slotfill_corpus,
    propose_slotfill_repair,
)

INST = SkillInstance(
    instance_id="prepared-corpus-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n")
CORPUS = ["def g(a, b):\n    return a + b\n",
          "def h(xs):\n    return sorted(xs)\n"]


def test_prepared_equals_plain_and_reusable():
    prepared = prepare_slotfill_corpus(CORPUS)
    plain = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_oracle_pytest_stub=True)
    for _ in range(2):
        r = propose_slotfill_repair(INST, prepared, confirm=True,
            max_candidates=50, experimental_oracle_pytest_stub=True)
        for key in ("status", "candidates_tried",
                    "oracle_subprocess_launches", "oracle_test_executions"):
            assert r[key] == plain[key]
        assert [c["rendered"] for c in r["candidate_records"]] == \
            [c["rendered"] for c in plain["candidate_records"]]
        assert r["corpus_prepared"] is True
        assert r["corpus_fingerprint"] == prepared.fingerprint
    assert plain["corpus_prepared"] is False
    assert plain["corpus_fingerprint"] is None
    assert prepare_slotfill_corpus(prepared) is prepared
    assert prepare_slotfill_corpus(CORPUS).fingerprint == prepared.fingerprint
    assert prepare_slotfill_corpus(CORPUS[::-1]).fingerprint != \
        prepared.fingerprint


def test_prepared_immutable_and_fail_closed():
    prepared = prepare_slotfill_corpus(CORPUS)
    with pytest.raises(dataclasses.FrozenInstanceError):
        prepared.fingerprint = "x"  # type: ignore[misc]
    with pytest.raises(ValueError, match="non-empty corpus"):
        prepare_slotfill_corpus([])
    with pytest.raises(ValueError, match="non-empty corpus"):
        prepare_slotfill_corpus([1])  # type: ignore[list-item]


def test_single_pass_counts_and_literal_tokens_cache():
    corpus = CORPUS + CORPUS  # every mold line twice
    prepared = prepare_slotfill_corpus(corpus)
    assert list(prepared.molds) == extract_molds(corpus)
    freq = dict(prepared.frequencies)
    for source in corpus:
        for line in source.splitlines():
            mold = extract_mold(line)
            if mold is not None:
                assert freq[mold] == 2
    mold = prepared.molds[0]
    assert mold.literal_tokens is mold.literal_tokens  # cached
    assert pickle.loads(pickle.dumps(prepared)) == prepared
    assert hash(pickle.loads(pickle.dumps(mold))) == hash(mold)


def test_prepared_freezes_corpus_literal_counters():
    corpus = ['"""doc 99"""\ndef g():\n    return "sep" + "sep" + str(7)\n',
              "def h():\n    return 'sep' + str(7.5) + str(True)\n"]
    prepared = prepare_slotfill_corpus(corpus)
    assert dict(prepared.corpus_string_literals) == {"'sep'": 3}
    assert dict(prepared.corpus_number_literals) == {"7": 1, "7.5": 1}
    # Hand-built/legacy prepared without counters: propose recomputes
    # and still matches the frozen-counter result exactly.
    legacy = dataclasses.replace(
        prepared, corpus_string_literals=(), corpus_number_literals=())
    flags = dict(confirm=True, max_candidates=10,
                 experimental_oracle_pytest_stub=True)
    frozen = propose_slotfill_repair(INST, prepared, **flags)
    recomputed = propose_slotfill_repair(INST, legacy, **flags)
    assert [c["rendered"] for c in frozen["candidate_records"]] == \
        [c["rendered"] for c in recomputed["candidate_records"]]
    assert frozen["candidates_tried"] == recomputed["candidates_tried"]


def test_mold_typed_tokens_cached_and_distance_stable():
    from aurix.evaluation.slotfill import (
        _mold_tokens, _structural_distance, _typed_tokens, extract_mold)
    mold = extract_mold("return a + b")
    assert mold is not None
    assert mold.typed_tokens is mold.typed_tokens
    assert _mold_tokens(mold) == list(mold.typed_tokens)
    target = _typed_tokens("return a - b")
    assert _structural_distance(mold, target) == 1
    assert _structural_distance(mold, _typed_tokens("return a + b")) == 0
    # Part-token cache (part_token_cache_e2e): shared immutable
    # tuple per literal part; _typed_tokens hands out a fresh
    # list, and masks fold parts without typed_tokens first.
    from aurix.evaluation.slotfill import Mold, _typed_tokens_tuple

    assert _typed_tokens_tuple("return ") is _typed_tokens_tuple("return ")
    handed_out = _typed_tokens("return a + b")
    handed_out.append(("literal", "!"))
    assert _typed_tokens("return a + b")[-1] != ("literal", "!")
    fresh = Mold(parts=mold.parts, slot_types=mold.slot_types)
    assert fresh._distance_masks == mold._distance_masks
    assert "typed_tokens" not in fresh.__dict__
    # Derived-by-parts cache (parts_derived_cache_e2e): fresh
    # molds with the same parts share immutable typed/literal,
    # but mask dicts are rebuilt per mold.
    assert fresh.typed_tokens is mold.typed_tokens
    assert fresh.literal_tokens is mold.literal_tokens
    fresh._distance_masks[0]["__probe__"] = 1
    other = Mold(parts=mold.parts, slot_types=mold.slot_types)
    assert "__probe__" not in other._distance_masks[0]


def test_lazy_instantiations_match_materialised():
    from aurix.evaluation.slotfill import (
        _LazyInstantiations, _instantiations, extract_mold)
    mold = extract_mold("return f(a, 'x', 1)")
    assert mold is not None
    values = {"name": ["a", "b"], "string": ["'x'", "'y'"],
              "number": ["1", "2", "3"]}
    lazy = _LazyInstantiations(mold, values)
    assert list(lazy) == _instantiations(mold, values)
    assert len(lazy) == 24  # f tambem e slot name
    assert lazy[0] is lazy[0]  # head combo cached for push/generate
    empty = _LazyInstantiations(
        mold, {"name": [], "string": ["'x'"], "number": ["1"]})
    assert len(empty) == 0 and list(empty) == []
    capped = _LazyInstantiations(mold, values, limit=5)
    assert list(capped) == _instantiations(mold, values, limit=5)
