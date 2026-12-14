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
