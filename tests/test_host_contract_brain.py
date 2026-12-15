"""Cerebro offline no contrato de host (2026-12-15): AEGIS (ou
qualquer host) pergunta, ensina e gere o cache so pelo contrato
JSON -- ask com sanitizacao pre-egress, fontes enderecaveis
(cache_id p/ feedback/invalidate, open_id p/ abrir), feedback que
ensina, stats/invalidate explicitos. Sem brain: brain_unavailable
sem mudar estado. O host nao liga rede/bracos pelo contrato.
"""
import json

import pytest

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import Arm, OfflineBrain

NOW = 1_700_000_000


def _host():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel peer offline",
                 links=[])
    seen = []

    def arm_handler(query):
        seen.append(query)
        return "fotossintese plantas luz energia oxigenio"

    brain = OfflineBrain(
        index=idx, online=True,
        arms=[Arm("busca", "online", arm_handler)])
    host = HostContract.from_index(idx, host="aegis", brain=brain)
    return host, brain, seen


def _ok(host, **req):
    reply = host.handle({"version": 1, **req})
    assert reply["ok"], reply
    json.dumps(reply)
    return reply["result"]


def test_ask_journey_sanitize_learn_feedback_invalidate():
    host, brain, seen = _host()
    # Miss local -> braco online, mas so com consulta sanitizada:
    # email redigido antes do egress, nunca visto pelo braco.
    ans = _ok(host, op="ask", now=NOW,
              query="fotossintese plantas contato lucas@exemplo.com")
    assert ans["status"] == "ok" and ans["outbound"] is True
    assert "email" in ans["redactions"]
    assert len(seen) == 1 and "@" not in seen[0]
    assert "lucas" not in seen[0]
    source = ans["sources"][0]
    assert source["cache_id"] and source["open_id"] is None

    # Segunda vez: cache local, zero egress novo.
    ans2 = _ok(host, op="ask", now=NOW + 1,
               query="fotossintese plantas energia solar")
    assert ans2["outbound"] is False and len(seen) == 1
    assert ans2["sources"][0]["cache_id"] == source["cache_id"]

    # Feedback util pelo contrato ensina vocabulario novo;
    # parafrase held-out passa a acertar offline.
    fb = _ok(host, op="feedback", doc_id=source["cache_id"],
             query="vegetais geram energia solar", useful=True)
    assert fb["learned"] is True
    assert fb["cache"]["feedback_positive"] == 1
    ans3 = _ok(host, op="ask", now=NOW + 2,
               query="vegetais geram energia")
    assert ans3["status"] == "ok" and ans3["outbound"] is False
    assert len(seen) == 1

    stats = _ok(host, op="cache_stats")
    assert stats["cache"]["docs"] == 1
    assert stats["cache"]["hits"] >= 2
    assert stats["pending"] == 0 and stats["online"] is True

    # Invalidacao explicita: doc sai, proxima pergunta volta ao
    # braco (reaprende), invalidar por fonte limpa de novo.
    inv = _ok(host, op="invalidate_cache",
              doc_id=source["cache_id"])
    assert inv["invalidated"] == 1 and inv["cache"]["docs"] == 0
    ans4 = _ok(host, op="ask", now=NOW + 3,
               query="fotossintese plantas energia solar")
    assert ans4["outbound"] is True and len(seen) == 2
    inv2 = _ok(host, op="invalidate_cache",
               source="braco-online:busca")
    assert inv2["invalidated"] == 1
    assert _ok(host, op="cache_stats")["cache"]["docs"] == 0


def test_ask_index_hit_open_id_opens_in_surface():
    host, _brain, seen = _host()
    ans = _ok(host, op="ask", now=NOW, query="peer offline")
    assert ans["outbound"] is False and seen == []
    source = ans["sources"][0]
    assert source["open_id"] == "web--a1"
    assert source["cache_id"] is None
    state = _ok(host, op="open", id=source["open_id"])
    assert state["current"] == "web--a1"


def test_ask_credential_blocked_never_reaches_arm_or_reply():
    host, _brain, seen = _host()
    reply = host.handle({"version": 1, "op": "ask", "now": NOW,
                         "query": "fotossintese senha=abc123xyz99"})
    assert reply["ok"] and reply["result"]["status"] == \
        "bloqueado_privacidade"
    assert reply["result"]["outbound"] is False
    assert seen == []
    assert "abc123xyz99" not in json.dumps(reply)


def test_brain_ops_without_brain_fail_closed():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer", body="peer offline")
    host = HostContract.from_index(idx, host="aegis")
    before = _ok(host, op="state")
    for req in ({"op": "ask", "query": "peer"},
                {"op": "feedback", "doc_id": "x", "query": "peer",
                 "useful": True},
                {"op": "cache_stats"},
                {"op": "invalidate_cache", "doc_id": "x"}):
        reply = host.handle({"version": 1, **req})
        assert not reply["ok"]
        assert reply["error"]["code"] == "brain_unavailable", req
    assert _ok(host, op="state") == before


def test_brain_ops_malformed_no_state_change():
    host, brain, seen = _host()
    _ok(host, op="ask", now=NOW, query="fotossintese plantas")
    before = _ok(host, op="cache_stats")
    bad = [
        ({"op": "ask", "query": 42}, "invalid"),
        ({"op": "ask", "query": "x" * 2001}, "invalid"),
        ({"op": "ask", "query": "peer", "now": True}, "invalid"),
        ({"op": "ask", "query": "peer", "now": -1}, "invalid"),
        ({"op": "ask", "query": "peer", "online": True},
         "invalid_request"),  # host nao liga rede pelo contrato
        ({"op": "feedback", "doc_id": "nope", "query": "peer",
          "useful": True}, "not_found"),
        ({"op": "feedback", "doc_id": "x", "query": "peer",
          "useful": "yes"}, "invalid"),
        ({"op": "invalidate_cache"}, "invalid"),
        ({"op": "invalidate_cache", "doc_id": "x",
          "source": "y"}, "invalid"),
        ({"op": "invalidate_cache", "doc_id": "nope"},
         "not_found"),
        ({"op": "invalidate_cache", "source": ""}, "invalid"),
    ]
    for req, code in bad:
        reply = host.handle({"version": 1, **req})
        assert not reply["ok"] and reply["error"]["code"] == code, \
            (req, reply)
    assert _ok(host, op="cache_stats") == before
    assert len(seen) == 1  # nenhum egress das requisicoes ruins


def test_from_index_rejects_divergent_brain_index():
    idx, other = ContentIndex(), ContentIndex()
    idx.register("web", "a1", title="Peer", body="peer")
    with pytest.raises(ValueError, match="brain.index"):
        HostContract.from_index(
            idx, host="aegis", brain=OfflineBrain(index=other))
    with pytest.raises(ValueError, match="brain.index"):
        HostContract.from_index(
            idx, host="aegis", brain=OfflineBrain())


def test_schema_advertises_brain_ops():
    schema = contract_schema()
    for op in ("ask", "feedback", "cache_stats",
               "invalidate_cache"):
        assert op in schema["ops"]
    assert schema["ops"]["ask"]["required"] == ["query"]
    assert schema["ops"]["feedback"]["required"] == [
        "doc_id", "query", "useful"]
    assert "brain_unavailable" in schema["error_codes"]


def test_pending_queue_drop_and_expire_via_contract():
    # Cerebro offline: miss enfileira so a forma sanitizada; o host
    # lista/cancela sem egress e poda cache vencido pelo contrato.
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer", body="peer offline")
    brain = OfflineBrain(index=idx, online=False)
    host = HostContract.from_index(idx, host="aegis", brain=brain)
    ans = _ok(host, op="ask", now=NOW,
              query="fotossintese plantas contato lucas@exemplo.com")
    assert ans["status"] == "sem_cache_offline"
    assert ans["outbound"] is False
    queue = _ok(host, op="pending_queue")
    assert queue["online"] is False and queue["capacity"] >= 1
    assert len(queue["pending"]) == 1
    assert "@" not in queue["pending"][0]
    assert "lucas" not in queue["pending"][0]
    # Indice invalido: erro codificado, fila intacta.
    for bad in ({"op": "drop_pending", "index": 1},
                {"op": "drop_pending", "index": True},
                {"op": "drop_pending", "index": -1},
                {"op": "expire_cache", "now": "x"},
                {"op": "pending_queue", "flush": True}):
        reply = host.handle({"version": 1, **bad})
        assert not reply["ok"], bad
    assert len(_ok(host, op="pending_queue")["pending"]) == 1
    dropped = _ok(host, op="drop_pending", index=0)
    assert dropped["pending"] == 0
    assert "@" not in dropped["dropped"]
    assert _ok(host, op="pending_queue")["pending"] == []
    # TTL: doc aprendido em NOW expira apos ttl; pending nao expira.
    brain.cache.learn(title="fotossintese", body="plantas luz",
                      source="teste", now=NOW)
    ttl = brain.cache.ttl
    assert _ok(host, op="expire_cache",
               now=NOW + ttl)["expired"] == 0
    out = _ok(host, op="expire_cache", now=NOW + ttl + 1)
    assert out["expired"] == 1 and out["cache"]["docs"] == 0
    schema = contract_schema()
    for op in ("pending_queue", "drop_pending", "expire_cache"):
        assert op in schema["ops"]


def test_pending_ops_without_brain_fail_closed():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer", body="peer offline")
    host = HostContract.from_index(idx, host="aegis")
    for req in ({"op": "pending_queue"},
                {"op": "drop_pending", "index": 0},
                {"op": "expire_cache", "now": NOW}):
        reply = host.handle({"version": 1, **req})
        assert not reply["ok"]
        assert reply["error"]["code"] == "brain_unavailable", req
