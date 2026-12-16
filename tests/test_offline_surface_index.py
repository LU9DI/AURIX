import json

import pytest

from aurix.content_index import ContentIndex
from aurix.peerweb import EmbeddedSurface


def _idx():
    idx = ContentIndex()
    idx.register("web", "a1", title="Navegação offline",
                 body="conteúdo público", links=["a2"])
    idx.register("web", "a2", title="Guia", body="navegação")
    return idx


def test_search_accent_and_case_insensitive():
    idx = _idx()
    assert idx.search("NAVEGACAO")[0]["id"] == "a1"
    assert idx.search("conteudo publico")[0]["id"] == "a1"
    # Active relaxed baseline: some-OOV query is rescued by the
    # present term; explicit AND keeps the historical empty.
    assert idx.search("navegacao ausente")[0]["id"] == "a1"
    assert idx.search("navegacao ausente",
                      candidates="and") == []
    assert idx.search("ausente total") == []  # all-OOV honest


def test_index_persistence_roundtrip_and_tamper_atomic(tmp_path):
    idx = _idx()
    path = tmp_path / "index.json"
    assert idx.save_to(path) == 2
    fresh = ContentIndex()
    assert fresh.load_from(path) == 2
    assert fresh.entries() == idx.entries()
    data = json.loads(path.read_text())
    data["entries"][0]["body"] = "adulterado"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        fresh.load_from(path)
    assert fresh.entries() == idx.entries()  # intacto


def test_surface_close_and_unpin_history():
    surf = EmbeddedSurface.from_index(_idx(), host="aegis")
    surf.open("web--a1")
    surf.follow_link(0)
    surf.pin_tab("web--a1")
    surf.close_tab(0)
    assert surf.tabs == [] and len(surf.spaces) == 2
    surf.close_space(1)  # atual -> volta ao histórico
    assert surf.current.url == "web--a1"
    before = surf.state()
    with pytest.raises(ValueError):
        surf.close_space(99)
    assert surf.state() == before
