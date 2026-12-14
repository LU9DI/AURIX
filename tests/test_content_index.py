import json

import pytest

from aurix.content_index import ContentIndex
from aurix.peerweb import EmbeddedSurface


def _idx():
    idx = ContentIndex()
    idx.register("web", "a1", title="Redes peer offline",
                 body="peer rede", links=["a2"])
    idx.register("web", "a2", title="Guia", body="peer offline peer")
    idx.register("docs", "d1", title="Outro", body="nada")
    return idx


def test_search_and_ranking():
    idx = _idx()
    hits = idx.search("peer offline")
    assert [(h["source"], h["id"]) for h in hits] == [("web", "a1"),
                                                      ("web", "a2")]
    assert idx.search("") == [] and idx.search("zzz") == []
    with pytest.raises(ValueError):
        idx.search("peer", limit=0)


def test_register_refusals():
    idx = _idx()
    with pytest.raises(ValueError):
        idx.register("web", "a1", title="x", body="y")
    with pytest.raises(ValueError):
        idx.register("web", "bad!", title="x", body="y")
    with pytest.raises(ValueError):
        idx.register("web", "a3", title="x", body="y",
                     links=["https://example.com"])


def test_manifest_roundtrip_atomic_and_credential():
    idx = _idx()
    other = ContentIndex()
    assert other.import_manifest(idx.export_manifest()) == 3
    assert other.import_manifest(idx.export_manifest()) == 0  # idempotent
    evil = json.loads(idx.export_manifest())
    evil["entries"][0]["token"] = "x"
    with pytest.raises(ValueError):
        ContentIndex().import_manifest(json.dumps(evil))
    conflict = json.loads(idx.export_manifest())
    conflict["entries"][0]["body"] = "mudado"
    conflict["entries"].append({"source": "novo", "id": "n1",
                                 "title": "t", "body": "b", "links": []})
    with pytest.raises(ValueError):
        idx.import_manifest(json.dumps(conflict))
    assert len(idx) == 3 and "novo" not in idx.sources()


def test_surfaces_independent_per_host():
    idx = _idx()
    aegis = EmbeddedSurface.from_index(idx, host="aegis")
    other = EmbeddedSurface.from_index(idx, host="outro")
    aegis.open("web--a1")
    aegis.follow_link(0)
    assert aegis.state()["current"] == "web--a2"
    assert other.state()["current"] is None
    assert aegis.search("peer offline")[0]["id"] == "a1"
    with pytest.raises(PermissionError):
        aegis.open("https://example.com")

def test_frames_mesh_prefetch_filedrop(tmp_path):
    from aurix.peerweb import FileDropChannel, LocalMeshPeer
    idx = _idx()
    for i in range(10):
        idx.register("web", f"x{i}", title=f"T{i}",
                     body="conteudo repetido " * 20, links=["a1"])
    frames = idx.export_frames()
    assert all(len(f) <= 12000 for f in frames)
    clone = ContentIndex()
    assert clone.import_frames(frames) == len(idx)
    bad = [frames[0].replace('"payload":"', '"payload":"Z', 1)] + frames[1:]
    victim = ContentIndex()
    with pytest.raises(ValueError):
        victim.import_frames(bad)
    assert len(victim) == 0
    a, b = ContentIndex(), ContentIndex()
    a.register("web", "a1", title="A", body="um")
    b.register("docs", "d1", title="D", body="dois")
    na, nb = LocalMeshPeer("na", a), LocalMeshPeer("nb", b)
    assert na.sync_with(nb) == 2 and na.sync_with(nb) == 0
    surf = EmbeddedSurface.from_index(idx, host="aegis")
    surf.open("web--a1")
    assert surf.prefetch() >= 1 and surf.cache_size() <= 16
    surf.follow_link(0)
    assert surf.prefetch_hits >= 1
    assert surf.back().url == "web--a1"
    assert surf.forward().url == "web--a2"
    ch = FileDropChannel(tmp_path)
    ch.write_frames(frames)
    assert ContentIndex().import_frames(ch.read_frames()) == len(idx)
