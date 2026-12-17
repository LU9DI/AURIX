"""Temporal dedupe: opt-in exact-copy collapse, newest represents.

Design/evidence: docs/TEMPORAL_DEDUPE.md. Default search fields/scores must stay
unchanged (equal-score ties canonical since PT determinism); nothing is deleted from the index.
"""
import pytest

from aurix.content_index import ContentIndex


def _flooded():
    idx = ContentIndex()
    for i in range(8):
        idx.register(f"s{i % 3}", f"dup{i}", title="Alpha beta",
                     body="alpha beta gamma delta")
    for i in range(8):
        idx.register("u", f"uniq{i}", title=f"Alpha beta {i}",
                     body=f"alpha beta unique{i} content{i}")
    return idx


def test_default_unchanged_and_no_extra_fields():
    idx = _flooded()
    hits = idx.search("alpha beta", limit=10)
    # Equal scores tie-break canonically by (source, id), not by
    # ingestion order (docs/PT_DETERMINISM.md); fields unchanged.
    assert [(h["source"], h["id"]) for h in hits] == [
        ("s0", "dup0"), ("s0", "dup3"), ("s0", "dup6"),
        ("s1", "dup1"), ("s1", "dup4"), ("s1", "dup7"),
        ("s2", "dup2"), ("s2", "dup5"),
        ("u", "uniq0"), ("u", "uniq1")]
    assert all(set(h) == {"source", "id", "title", "score"}
               for h in hits)
    assert idx.search("alpha beta", limit=10, dedupe="none") == hits


def test_temporal_collapses_copies_newest_represents():
    idx = _flooded()
    hits = idx.search("alpha beta", limit=10, dedupe="temporal")
    assert [h["id"] for h in hits] == (
        ["dup7"] + [f"uniq{i}" for i in range(8)])
    assert hits[0]["source"] == "s1"
    assert hits[0]["duplicates_suppressed"] == 7
    assert hits[0]["suppressed_ids"] == [
        f"s{i % 3}/dup{i}" for i in range(7)]
    assert all(h["duplicates_suppressed"] == 0
               and h["suppressed_ids"] == [] for h in hits[1:])
    # Index itself untouched: every copy still registered.
    assert len(idx) == 16
    assert idx.get("s0", "dup0") is not None


def test_accent_case_variants_are_copies_edited_version_is_not():
    idx = ContentIndex()
    idx.register("a", "v1", title="Navegação", body="conteúdo original")
    idx.register("b", "v2", title="navegacao", body="CONTEUDO ORIGINAL")
    idx.register("c", "v3", title="Navegação",
                 body="conteúdo original revisado")
    idx.register("d", "v4", title="Outro título",
                 body="conteúdo original")
    hits = idx.search("conteudo original", limit=10,
                      dedupe="temporal")
    by_id = {h["id"]: h for h in hits}
    # v1/v2 identical normalized content -> one slot, newest (v2).
    # v3 edited body and v4 different title keep their own slots.
    assert set(by_id) == {"v2", "v3", "v4"}
    assert by_id["v2"]["duplicates_suppressed"] == 1
    assert by_id["v2"]["suppressed_ids"] == ["a/v1"]


def test_replace_restamps_newest_and_remove_drops_fingerprint():
    idx = ContentIndex()
    idx.register("a", "old", title="Alpha", body="alpha beta")
    idx.register("b", "new", title="Alpha", body="alpha beta")
    hits = idx.search("alpha", dedupe="temporal")
    assert [h["id"] for h in hits] == ["new"]
    # Replacing the old copy makes it the newest representative.
    idx.replace("a", "old", title="Alpha", body="alpha beta")
    hits = idx.search("alpha", dedupe="temporal")
    assert [h["id"] for h in hits] == ["old"]
    assert hits[0]["suppressed_ids"] == ["b/new"]
    # Removing it leaves the other copy, nothing suppressed.
    idx.remove("a", "old")
    hits = idx.search("alpha", dedupe="temporal")
    assert [h["id"] for h in hits] == ["new"]
    assert hits[0]["duplicates_suppressed"] == 0


def test_relaxed_fallback_and_rankings_also_dedupe():
    idx = _flooded()
    # "zzz" absent -> relaxed OR fallback over alpha/beta.
    for ranking in ("current", "idf", "bm25"):
        hits = idx.search("alpha beta zzz", limit=10,
                          ranking=ranking, dedupe="temporal")
        ids = [h["id"] for h in hits]
        assert ids.count("dup7") == 1
        assert not any(i.startswith("dup") and i != "dup7"
                       for i in ids)
        assert len(ids) == 9


def test_suppressed_ids_capped_count_exact():
    idx = ContentIndex()
    for i in range(30):
        idx.register("s", f"c{i}", title="Alpha", body="alpha beta")
    hits = idx.search("alpha", limit=5, dedupe="temporal")
    assert len(hits) == 1
    assert hits[0]["id"] == "c29"
    assert hits[0]["duplicates_suppressed"] == 29
    assert len(hits[0]["suppressed_ids"]) == 20


def test_invalid_dedupe_refused_and_tokenless_never_groups():
    idx = ContentIndex()
    idx.register("a", "e1", title="", body="")
    idx.register("b", "e2", title="", body="")
    idx.register("c", "real", title="Alpha", body="alpha")
    with pytest.raises(ValueError):
        idx.search("alpha", dedupe="fuzzy")
    # Tokenless entries cannot match, and dedupe adds nothing.
    hits = idx.search("alpha", dedupe="temporal")
    assert [h["id"] for h in hits] == ["real"]
    assert idx.search("oovterm", dedupe="temporal") == []
