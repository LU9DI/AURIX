"""Exact bounded top-k + O(1) ingestion sequence (2026-12-17).

Search without dedupe used to sort and materialise every
candidate only to slice ``limit <= 100``; bulk ingestion scanned
``max(_seq.values())`` per register (O(n^2)). Both are now
bounded/counter-based with byte-identical results: these tests
pin equivalence against the full-list path (``top=None``) across
rankings, candidate modes, excludes and score ties, and pin the
canonical tie order after remove/replace/import.
"""
import random

from aurix.content_index import ContentIndex


def _corpus(n=600):
    rng = random.Random(20261217)
    vocab = ["alpha", "beta", "gamma", "delta", "rede", "peer",
             "offline", "guia", "dados", "busca"]
    idx = ContentIndex()
    for i in range(n):
        body = " ".join(rng.choice(vocab)
                        for _ in range(rng.randint(1, 12)))
        idx.register("s", f"d{i}", title=f"doc {rng.choice(vocab)}",
                     body=body)
    return idx


def test_topk_matches_full_list_every_mode():
    idx = _corpus()
    queries = ["alpha", "alpha beta", "alpha beta gamma",
               "alpha ausente", "rede peer offline guia",
               "ausente1 ausente2"]
    for query in queries:
        for ranking in ("current", "idf", "bm25"):
            for candidates in ("and", "relaxed"):
                full = idx._ranked(query, ranking=ranking,
                                   candidates=candidates, top=None)
                for limit in (1, 3, 10, 100):
                    got = idx.search(query, limit=limit,
                                     ranking=ranking,
                                     candidates=candidates)
                    assert got == full[:limit], (
                        query, ranking, candidates, limit)


def test_topk_matches_full_list_with_exclude_and_ties():
    idx = ContentIndex()
    for i in range(50):  # identical scores: canonical key tie-break
        idx.register("s", f"d{i}", title="alpha", body="beta")
    exclude = [("s", f"d{i}") for i in range(0, 50, 2)]
    for ranking in ("current", "idf", "bm25"):
        full = idx._ranked("alpha beta", ranking=ranking,
                           candidates="relaxed",
                           exclude=frozenset(exclude), top=None)
        got = idx.search("alpha beta", limit=10, ranking=ranking,
                         exclude=exclude)
        assert got == full[:10]
        # Canonical (source, id) string order, not ingestion order.
        assert [h["id"] for h in got] == sorted(
            f"d{i}" for i in range(1, 50, 2))[:10]


def test_dedupe_still_refills_from_deeper_candidates():
    idx = ContentIndex()
    for i in range(15):
        idx.register("s", f"copy{i}", title="alpha", body="beta")
    idx.register("s", "distinct", title="alpha", body="beta gama")
    hits = idx.search("alpha", limit=2, dedupe="temporal")
    assert len(hits) == 2
    assert hits[0]["duplicates_suppressed"] == 14


def test_canonical_tie_order_after_remove_replace_import():
    idx = ContentIndex()
    for name in ("a", "b", "c"):
        idx.register("s", name, title="alpha", body="beta")
    idx.remove("s", "c")          # newest removed
    idx.register("s", "d", title="alpha", body="beta")
    assert [h["id"] for h in idx.search("alpha")] == ["a", "b", "d"]
    idx.replace("s", "a", title="alpha", body="beta")
    # Canonical tie order (docs/PT_DETERMINISM.md): replace/remove/
    # re-register no longer move an entry within equal scores.
    assert [h["id"] for h in idx.search("alpha")] == ["a", "b", "d"]
    clone = ContentIndex()
    clone.import_manifest(idx.export_manifest())
    clone.register("s", "e", title="alpha", body="beta")
    assert [h["id"] for h in clone.search("alpha")] == [
        "a", "b", "d", "e"]
