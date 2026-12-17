"""PT determinism gate (2026-12-17): same entry set, any ingestion
order, byte-identical output.  Synthetic PT only; no spent holdout
(NFCorpus/FiQA/ArguAna/SQuAD) touched, no ranking/default change
beyond canonical equal-score tie order (docs/PT_DETERMINISM.md).
"""
import hashlib
import itertools
import json
import os
import subprocess
import sys
import unicodedata

from aurix.content_index import ContentIndex
from aurix.phrase_search import search_phrase_reranked
from aurix.proximity_rerank import search_proximity
from aurix.stopword_additive import search_stopwords_additive
from aurix.stopword_search import search_stopwords

DOCS = [
    ("fonte", "b-doc", "Navegação segura",
     "A vacinação é para a população do coração"),
    ("fonte", "a-doc", "Navegação segura",
     "A vacinação é para a população do coração"),
    ("outra", "c-doc", "AÇÃO e informação",
     "Informação sobre vacinação no posto de saúde"),
    ("outra", "d-doc", "Saúde pública",
     "A campanha de vacinação não é obrigatória"),
    ("fonte", "e-doc", "Coração e ação",
     "Você também já viu a navegação?"),
]
QUERIES = ["navegação vacinação", "VACINAÇÃO coração",
           "vacinação posto inexistente", "saúde",
           "o que é a vacinação para a população"]


def build(order, form="NFC", upper=False):
    idx = ContentIndex()
    for i in order:
        source, cid, title, body = DOCS[i]
        title = unicodedata.normalize(form, title)
        body = unicodedata.normalize(form, body)
        if upper:
            title, body = title.upper(), body.upper()
        idx.register(source, cid, title=title, body=body)
    return idx


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()


def snapshot(idx):
    out = []
    for query in QUERIES:
        for ranking in ("current", "idf", "bm25"):
            for candidates in ("relaxed", "and"):
                out.append(idx.search(query, ranking=ranking,
                                      candidates=candidates))
        out.append(search_stopwords(idx, query))
        out.append(search_stopwords_additive(idx, query))
        out.append(search_phrase_reranked(idx, query))
        out.append(search_proximity(idx, query))
        out.append(idx.vocabulary_report(query))
        out.append(idx.suggest_terms(query + " vacinacaoo"))
    out.append(idx.entries())
    out.append(idx.sources())
    return canon(out)


def test_byte_identical_across_all_ingestion_orders():
    expected = snapshot(build(range(len(DOCS))))
    for order in itertools.permutations(range(len(DOCS))):
        assert snapshot(build(order)) == expected, order


def test_export_and_save_byte_identical_across_orders(tmp_path):
    base = build(range(len(DOCS)))
    for order in [(4, 3, 2, 1, 0), (2, 0, 4, 1, 3)]:
        idx = build(order)
        assert idx.export_manifest() == base.export_manifest()
        assert idx.export_frames() == base.export_frames()
        path = tmp_path / f"idx{order[0]}.json"
        idx.save_to(path)
        base_path = tmp_path / "base.json"
        base.save_to(base_path)
        assert path.read_bytes() == base_path.read_bytes()
        clone = ContentIndex()
        clone.import_manifest(idx.export_manifest())
        assert snapshot(clone) == snapshot(base)


def test_pre_canonical_save_file_still_loads(tmp_path):
    # Old files digested entries in ingestion order; loading must
    # not break (checksum still binds the exact stored list).
    entries = [dict(zip(("source", "id", "title", "body"),
                         (s, i, t, b)), links=[])
               for s, i, t, b in reversed(DOCS)]
    payload = {"version": 1, "kind": "aurix-index",
               "sha256": hashlib.sha256(canon(entries)).hexdigest(),
               "entries": entries}
    path = tmp_path / "old.json"
    path.write_bytes(canon(payload))
    idx = ContentIndex()
    assert idx.load_from(path) == len(DOCS)
    assert snapshot(idx) == snapshot(build(range(len(DOCS))))


def test_nfc_nfd_case_and_accent_equivalence():
    ref = build(range(len(DOCS)))
    for form, upper in (("NFD", False), ("NFC", True), ("NFD", True)):
        idx = build(range(len(DOCS)), form=form, upper=upper)
        for query in QUERIES:
            for variant in (query, unicodedata.normalize("NFD", query),
                            query.upper(),
                            "navegacao vacinacao" if query == QUERIES[0]
                            else query):
                got = [(h["source"], h["id"], h["score"])
                       for h in idx.search(variant)]
                want = [(h["source"], h["id"], h["score"])
                        for h in ref.search(query)]
                assert got == want, (form, upper, variant)


def test_pt_stopwords_fold_and_negation_kept():
    idx = build(range(len(DOCS)))
    hits = search_stopwords(
        idx, "o que é a vacinação para a população, você também já?")
    assert hits and hits[0]["removed_stopwords"] == [
        "o", "que", "e", "a", "para", "voce", "tambem", "ja"]
    hits = search_stopwords(idx, "vacinação não obrigatória")
    assert all("nao" not in h["removed_stopwords"] for h in hits)
    assert hits[0]["id"] == "d-doc"


def test_ties_canonical_and_replace_remove_neutral():
    idx = ContentIndex()
    for name in ("z", "m", "a"):
        idx.register("s", name, title="ação", body="coração")
    assert [h["id"] for h in idx.search("ação")] == ["a", "m", "z"]
    idx.replace("s", "a", title="ação", body="coração")
    assert [h["id"] for h in idx.search("ação")] == ["a", "m", "z"]
    idx.remove("s", "m")
    idx.register("s", "m", title="ação", body="coração")
    assert [h["id"] for h in idx.search("ação")] == ["a", "m", "z"]


def test_temporal_dedupe_recency_is_the_documented_exception():
    # Representative = most recently ingested copy by design; the
    # suppressed count and group rank stay order-invariant.
    for order in [(0, 1), (1, 0)]:
        idx = build(order)
        hits = idx.search("navegação", dedupe="temporal")
        assert len(hits) == 1
        assert hits[0]["duplicates_suppressed"] == 1
        assert hits[0]["id"] == DOCS[order[-1]][1]


def test_hash_seed_independence():
    code = (
        "import json;"
        "from tests.test_pt_determinism import build, snapshot;"
        "print(snapshot(build([3,0,4,1,2])).decode())")
    outs = []
    for seed in ("0", "1", "42"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        outs.append(subprocess.run(
            [sys.executable, "-c", code], capture_output=True,
            text=True, env=env, check=True).stdout)
    assert outs[0] == outs[1] == outs[2]
