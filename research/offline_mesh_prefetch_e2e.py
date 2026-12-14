"""Ciclo offline: prefetch/mesh/replica-compressao/canal alternativo.

Gate fixado ANTES de implementar (2026-12-14), fixtures locais,
AURIX_OFFLINE=1, socket/DNS contando externas==0. PASSOU iff:
1. Indice 60 entradas/4 fontes; busca AND top3 exata; escala 2000
   entradas busca correta (indice invertido, sem varrer corpo).
2. Replica/compressao por interface (stdlib, sem codigo Zion/HPSI):
   frames cada <=12000 chars (1 envelope peer), bytes frames <=50%
   do manifesto JSON cru; import atomico; frame corrompido e frame
   faltante recusados (2) sem mutacao parcial.
3. Mesh local peer explicito (sem descoberta/central): 4 nos com
   subconjuntos sobrepostos convergem p/ 60/60 em <=3 rodadas ring,
   <=12 sincronizacoes, re-sync transfere 0 (idempotente).
4. Prefetch preditivo na superficie embutivel: cache <=16, abrir
   vizinho prefetchado = hit>=1, 0 abas default, back/forward ok,
   URL externa recusada estado intacto; 2 hosts independentes e
   superficie viva ve entrada registrada apos criacao.
5. Canal alternativo file-drop: frames em diretorio local importam
   em indice novo busca identica; arquivo adulterado recusado.
Ideias avaliadas e NAO adotadas neste ciclo (registrar no resultado):
radio/BLE/LoRa (sem hardware), DHT/descoberta (contraria peer
explicito), CRDT/erasure-coding (complexidade sem necessidade na
fixture), embeddings semanticos (fora do gargalo offline).
Sem claim de rede real/mesh fisico/conteudo total.
"""
from __future__ import annotations
import json
import os
import pathlib
import socket
import sys
import tempfile
from datetime import UTC, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ["AURIX_OFFLINE"] = "1"
THRESHOLDS = {"external_attempts_max": 0, "entries": 60, "sources": 4,
 "frame_max_chars": 12000, "compressed_ratio_max": 0.5,
 "mesh_nodes": 4, "mesh_rounds_max": 3, "mesh_syncs_max": 12,
 "prefetch_cache_max": 16, "prefetch_hits_min": 1, "refusals": 4,
 "fixed_before_running": "2026-12-14"}
REJECTED = ["radio/BLE/LoRa: sem hardware p/ validar",
 "DHT/descoberta: contraria peer explicito/sem central",
 "CRDT/erasure-coding: complexidade sem necessidade na fixture",
 "embeddings semanticos: fora do gargalo offline"]

def fixture():
    from aurix.content_index import ContentIndex
    idx = ContentIndex()
    for i in range(60):
        src = ["web", "docs", "peer-x", "arquivo"][i % 4]
        nxt = f"e{(i + 1) % 60}"
        title = "Peer offline guia" if i < 3 else f"Tema {i}"
        body = ("peer offline conteudo local repetido para compressao " * 8
                + f"unico{i}")
        idx.register(src, f"e{i}", title=title, body=body, links=[nxt])
    return idx

def main():
    attempts = {"n": 0}
    def blocked(*a, **k):
        attempts["n"] += 1
        raise AssertionError("external network")
    socket.create_connection = socket.getaddrinfo = blocked
    socket.socket.connect = blocked
    try:
        import httpx  # noqa
    except ModuleNotFoundError:
        import types
        stub = types.ModuleType("httpx")
        class _S:
            def __init__(self, *a, **k):
                attempts["n"] += 1
                raise AssertionError("httpx offline")
        stub.Client = stub.Timeout = stub.Request = stub.Response = _S
        stub.BaseTransport = object
        stub.HTTPError = stub.ConnectError = type("E", (Exception,), {})
        sys.modules["httpx"] = stub
    from aurix.content_index import ContentIndex
    from aurix.peerweb import EmbeddedSurface, FileDropChannel, LocalMeshPeer
    checks, refusals, metrics = {}, 0, {}
    idx = fixture()
    checks["entries_sources"] = len(idx) == 60 and len(idx.sources()) == 4
    hits = idx.search("peer offline", limit=3)
    checks["search_top3"] = [h["id"] for h in hits] == ["e0", "e1", "e2"]
    big = ContentIndex()
    for i in range(2000):
        big.register("web", f"b{i}", title=f"T{i}",
                     body=f"comum termo{i % 50} fim")
    checks["scale_2000"] = [h["id"] for h in big.search("comum termo7", limit=3)] == ["b7", "b57", "b107"]
    # frames / compressao / atomico
    frames = idx.export_frames()
    raw = len(idx.export_manifest())
    metrics.update(frames=len(frames), frame_max=max(map(len, frames)),
                   raw_bytes=raw, frame_bytes=sum(map(len, frames)),
                   ratio=round(sum(map(len, frames)) / raw, 4))
    checks["frames_bounded_compressed"] = (
        metrics["frame_max"] <= 12000 and metrics["ratio"] <= 0.5)
    clone = ContentIndex()
    added = clone.import_frames(frames)
    checks["frames_roundtrip"] = added == 60 and len(clone) == 60
    bad = list(frames)
    bad[0] = bad[0].replace('"payload":"', '"payload":"X', 1) \
        if '"payload":"' in bad[0] else bad[0][:-2] + "xx"
    for cand in (bad, frames[:-1]):
        victim = ContentIndex()
        try:
            victim.import_frames(cand)
        except ValueError:
            refusals += 1
        checks.setdefault("frames_atomic_refusals", True)
        checks["frames_atomic_refusals"] &= len(victim) == 0
    # mesh ring explicito
    nodes = []
    for n in range(4):
        sub = ContentIndex()
        for e in idx.entries():
            if int(e["id"][1:]) % 4 in (n, (n + 1) % 4):
                sub.register(e["source"], e["id"], title=e["title"],
                             body=e["body"], links=e["links"])
        nodes.append(LocalMeshPeer(f"no{n}", sub))
    rounds = syncs = 0
    while not all(len(n.index) == 60 for n in nodes) and rounds < 3:
        syncs += LocalMeshPeer.gossip_round(nodes)
        rounds += 1
    metrics.update(mesh_rounds=rounds, mesh_syncs=syncs,
                   mesh_sizes=[len(n.index) for n in nodes])
    checks["mesh_converges"] = (all(len(n.index) == 60 for n in nodes)
                                and rounds <= 3 and syncs <= 12)
    checks["mesh_idempotent"] = nodes[0].sync_with(nodes[1]) == 0
    # superficie viva + prefetch + historico
    surf = EmbeddedSurface.from_index(idx, host="aegis")
    other = EmbeddedSurface.from_index(idx, host="outro")
    idx.register("web", "novo1", title="Novo vivo", body="peer offline novo")
    surf.open("web--e0")
    prefetched = surf.prefetch()
    surf.follow_link(0)  # e1 (docs--e1) vizinho prefetchado
    metrics.update(prefetched=prefetched, cache=surf.cache_size(),
                   hits=surf.prefetch_hits)
    checks["prefetch"] = (prefetched >= 1 and surf.cache_size() <= 16
                          and surf.prefetch_hits >= 1)
    checks["live_surface"] = surf.open("web--novo1").url == "web--novo1"
    checks["history_tabs"] = (surf.back().url == "docs--e1"
        and surf.forward().url == "web--novo1"
        and surf.state()["tabs"] == [] and other.state()["current"] is None)
    before = surf.state()
    try:
        surf.open("https://example.com/x")
    except PermissionError:
        refusals += 1
    checks["external_refused"] = surf.state() == before
    # canal alternativo file-drop
    with tempfile.TemporaryDirectory() as td:
        ch = FileDropChannel(pathlib.Path(td))
        ch.write_frames(frames)
        via_file = ContentIndex()
        via_file.import_frames(ch.read_frames())
        checks["file_drop"] = [h["id"] for h in via_file.search(
            "peer offline", limit=3)] == ["e0", "e1", "e2"]
        f0 = sorted(pathlib.Path(td).glob("*.json"))[0]
        f0.write_text(f0.read_text().replace('"payload":"', '"payload":"Y', 1))
        victim = ContentIndex()
        try:
            victim.import_frames(ch.read_frames())
        except ValueError:
            refusals += 1
        checks["file_drop_tamper_refused"] = len(victim) == 0
    checks["refusals"] = refusals == THRESHOLDS["refusals"]
    checks["external_attempts"] = attempts["n"] == 0
    passed = all(checks.values())
    out = {"name": "offline-mesh-prefetch", "thresholds": THRESHOLDS,
           "checks": checks, "metrics": metrics, "refusals": refusals,
           "external_attempts": attempts["n"], "rejected_ideas": REJECTED,
           "adopted_ideas": ["prefetch preditivo vizinhos", "mesh local ring explicito",
             "replica frames comprimidos c/ checksum", "canal file-drop"],
           "verdict": "PASSOU" if passed else "FALHOU",
           "ran_at": datetime.now(UTC).isoformat()}
    p = pathlib.Path(__file__).with_name(
        "results-offline-mesh-prefetch-2026-12-14.json")
    p.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out))
    return 0 if passed else 1

if __name__ == "__main__":
    raise SystemExit(main())
