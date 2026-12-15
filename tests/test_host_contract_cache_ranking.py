"""Fatias 2026-12-15: contrato de host (AEGIS = um host), cache
que aprende com feedback, experimento de ranking opt-in medido.
Numeros sao de fixture autoral rotulada -- nao paridade, nao
generalizacao alem do que o fixture mede (dito em cada teste).
"""
import json

import pytest

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import SemanticCache


def _index() -> ContentIndex:
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo local navegavel sem rede",
                 links=["a2"])
    idx.register("web", "a2", title="Cache local",
                 body="respostas aprendidas com proveniencia")
    return idx


def test_host_contract_aegis_and_other_host_independent():
    idx = _index()
    aegis = HostContract.from_index(idx, host="aegis")
    other = HostContract.from_index(idx, host="outro-host")
    desc = aegis.handle({"version": 1, "op": "describe"})
    assert desc["ok"] and desc["result"]["host"] == "aegis"
    assert desc["result"]["contract"] == contract_schema()
    found = aegis.handle({"version": 1, "op": "search",
                          "query": "peer offline"})
    assert found["ok"] and found["result"][0]["id"] == "a1"
    opened = aegis.handle({"version": 1, "op": "open",
                           "id": "web--a1"})
    assert opened["ok"]
    assert opened["result"]["current"] == "web--a1"
    followed = aegis.handle({"version": 1, "op": "follow_link",
                             "index": 0})
    assert followed["result"]["current"] == "web--a2"
    back = aegis.handle({"version": 1, "op": "back"})
    assert back["result"]["current"] == "web--a1"
    # Outro host: estado proprio, nao viu a navegacao do AEGIS.
    state = other.handle({"version": 1, "op": "state"})
    assert state["result"]["current"] is None
    json.dumps([desc, found, opened, followed, back, state])


def test_host_contract_fail_closed_no_state_change():
    host = HostContract.from_index(_index(), host="aegis")
    host.handle({"version": 1, "op": "open", "id": "web--a1"})
    before = host.handle({"version": 1, "op": "state"})["result"]
    bad = [
        (None, "invalid_request"),
        ({"version": 2, "op": "state"}, "unsupported_version"),
        ({"version": 1, "op": "fetch"}, "unknown_op"),
        ({"version": 1, "op": "open"}, "invalid_request"),
        ({"version": 1, "op": "open", "id": "web--a1",
          "extra": 1}, "invalid_request"),
        ({"version": 1, "op": "open",
          "id": "https://example.com"}, "external_url_refused"),
        ({"version": 1, "op": "open", "id": "web--nope"},
         "not_found"),
        ({"version": 1, "op": "search", "query": 42}, "invalid"),
        ({"version": 1, "op": "search", "query": "peer",
          "ranking": "magico"}, "invalid"),
    ]
    for request, code in bad:
        reply = host.handle(request)
        assert not reply["ok"] and reply["error"]["code"] == code
    after = host.handle({"version": 1, "op": "state"})["result"]
    assert after == before


def test_host_contract_snapshot_restore_roundtrip():
    host = HostContract.from_index(_index(), host="aegis")
    host.handle({"version": 1, "op": "open", "id": "web--a2"})
    snap = host.handle({"version": 1, "op": "snapshot"})["result"]
    fresh = HostContract.from_index(_index(), host="aegis")
    restored = fresh.handle({"version": 1, "op": "restore",
                             "snapshot": snap})
    assert restored["ok"]
    assert restored["result"]["current"] == "web--a2"
    # Snapshot de outro host nao restaura aqui.
    alien = HostContract.from_index(_index(), host="outro")
    reply = alien.handle({"version": 1, "op": "restore",
                          "snapshot": snap})
    assert not reply["ok"]


# Cache que aprende: feedback util cria ponte de vocabulario
# (alias). Held-out = parafrase nunca vista, compartilhando 3/4
# tokens com a consulta de feedback e ~0 com o doc. Mede so isso:
# 0/6 -> 6/6 neste fixture autoral (2026-12-15), threshold padrao.
_LEARN_CASES = [
    ("Fotossintese", "plantas luz solar energia oxigenio folhas",
     "vegetais geram energia solar", "vegetais geram energia"),
    ("Gravidade", "planetas sol massa atracao orbita",
     "mundos orbitam estrela massa", "mundos orbitam estrela"),
    ("Vacina", "vacina sistema imune virus protecao",
     "imunizacao defende organismo infeccao",
     "imunizacao defende organismo"),
    ("Mares", "lua oceano agua nivel costa",
     "astro atrai mares litoral", "astro atrai litoral"),
    ("Evaporacao", "agua vapor calor superficie liquido",
     "umidade sobe aquecimento reservatorio",
     "umidade sobe aquecimento"),
    ("Eletricidade", "corrente fios tensao circuito energia",
     "fluxo cabos voltagem rede eletrica", "fluxo cabos voltagem"),
]


def test_cache_learns_from_feedback_heldout_paraphrase():
    before = after = 0
    for title, body, feedback_q, held_q in _LEARN_CASES:
        cache = SemanticCache()
        doc = cache.learn(title=title, body=body, source="s",
                          now=100)
        cache.learn(title="Receita", source="s", now=100,
                    body="farinha ovos acucar forno chocolate")
        cache.learn(title="Futebol", source="s", now=100,
                    body="gol partida campeonato torcida estadio")
        before += title in [h["title"] for h in
                            cache.search(held_q, now=101)]
        assert cache.feedback(doc, feedback_q, useful=True)
        after += title in [h["title"] for h in
                           cache.search(held_q, now=101)]
    assert (before, after) == (0, 6)


def test_cache_feedback_negative_demotes_and_persists():
    cache = SemanticCache()
    doc = cache.learn(title="Magma", source="s", now=100,
                      body="magma vulcao lava erupcao rocha")
    assert cache.search("magma vulcao", now=101)
    assert cache.feedback(doc, "magma vulcao", useful=False)
    assert cache.feedback(doc, "magma vulcao", useful=False)
    assert cache.search("magma vulcao", now=101) == []
    # Persiste no snapshot; snapshot antigo (sem alias/demoted)
    # continua importavel.
    state = cache.export_state()
    restored = SemanticCache.import_state(
        json.loads(json.dumps(state)))
    assert restored.search("magma vulcao", now=101) == []
    legacy = json.loads(json.dumps(state))
    for entry in legacy["docs"]:
        entry.pop("alias"), entry.pop("demoted")
    assert SemanticCache.import_state(legacy).search(
        "magma vulcao", now=101)
    # Positivo reabilita; doc inexistente nao inventa aprendizado;
    # credencial nunca vira alias.
    assert cache.feedback(doc, "magma vulcao", useful=True)
    assert cache.search("magma vulcao", now=101)
    assert not cache.feedback("nope", "magma", useful=True)
    with pytest.raises(ValueError):
        cache.feedback(doc, "senha=abc123xyz", useful=True)
    stats = cache.stats()
    assert stats["feedback_positive"] == 1
    assert stats["feedback_negative"] == 2


# Ranking: experimento opt-in, default inalterado (decisao do
# mantenedor). Fixture rotulado: relevante tem termo raro no
# titulo, distrator repete termos comuns no corpo. Medido
# 2026-12-15: current top1 0/10 MRR 0.500; idf top1 10/10
# MRR 1.000. Fixture autoral enviesado p/ termo raro -- nao prova
# ganho em corpus real; so justifica manter o experimento.
_TOPICS = [("rede", "dados", "quasar"), ("saude", "publica",
           "genoma"), ("energia", "solar", "perovskita"),
           ("transporte", "urbano", "maglev"), ("clima", "global",
           "criosfera"), ("musica", "classica", "clavicordio"),
           ("historia", "antiga", "cuneiforme"), ("esporte",
           "olimpico", "pentatlo"), ("lingua", "portuguesa",
           "prosodia"), ("economia", "digital", "tokenizacao")]


def _ranking_fixture():
    idx, queries = ContentIndex(), []
    for i, (a, b, rare) in enumerate(_TOPICS):
        for j in range(8):
            idx.register("web", f"c{i}-{j}",
                         title=f"{a} {b} guia",
                         body=f"{a} {b} " * 3 + "conteudo generico")
        idx.register("web", f"rel{i}", title=f"{rare} {a}",
                     body=f"{b} observacao {rare}")
        idx.register("web", f"dist{i}", title=f"{a} {b}",
                     body=f"{a} {b} " * 10 + rare)
        queries.append((f"{a} {b} {rare}", f"rel{i}"))
    return idx, queries


def test_ranking_idf_experiment_measured_default_unchanged():
    idx, queries = _ranking_fixture()
    measured = {}
    for ranking in ("current", "idf"):
        top1 = mrr = 0
        for query, relevant in queries:
            ids = [h["id"] for h in
                   idx.search(query, ranking=ranking)]
            top1 += ids[0] == relevant
            mrr += 1 / (ids.index(relevant) + 1)
        measured[ranking] = (top1, round(mrr / len(queries), 3))
    assert measured == {"current": (0, 0.5), "idf": (10, 1.0)}
    # Default = current (mesma ordem/scores), conjunto igual.
    query, _ = queries[0]
    assert idx.search(query) == idx.search(query,
                                            ranking="current")
    assert {h["id"] for h in idx.search(query)} == \
        {h["id"] for h in idx.search(query, ranking="idf")}
    with pytest.raises(ValueError):
        idx.search(query, ranking="magico")
