from aurix.memory.pt_en import expand_query_text, fold, pt_en_equivalents
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory


def test_fold_and_dictionary():
    assert fold("Memória") == "memoria"
    assert "memory" in pt_en_equivalents("memória")
    assert "files" in pt_en_equivalents("arquivos")
    assert pt_en_equivalents("xylophone") == ()


def test_cognate_suffix_rules():
    assert "information" in pt_en_equivalents("informação")
    assert "possible" in pt_en_equivalents("possível")


def test_expand_query_text_keeps_original():
    out = expand_query_text("busca na memória", ["busca", "memória"])
    assert out.startswith("busca na memória")
    assert "search" in out and "memory" in out
    assert expand_query_text("plain english", ["plain", "english"]) == "plain english"


def test_retrieval_opt_in_only(tmp_path):
    store = SQLiteMemory(tmp_path / "m.db")
    store.add("bench", "Memory search ranks recent records in scope")
    store.add("bench", "Docker image network disabled for tests")
    off = retrieve_memories(store, "busca na memória", scope="bench", limit=3)
    on = retrieve_memories(
        store, "busca na memória", scope="bench", limit=3, pt_en_expansion=True
    )
    assert on and "Memory search" in on[0]["content"]
    assert not off or off[0]["lexical_score"] < on[0]["lexical_score"]
