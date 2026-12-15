"""cache_search: busca offline pura na biblioteca aprendida.

Host acha o que o Aurix ja sabe sem ask: sem braco (mesmo
online), sem fila pending, sem outbound. Consulta sanitizada
antes de casar (bloqueada = hits[] sem oraculo/stats), hits
sem corpo re-sanitizados na leitura igual open_cache.
"""
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import Arm, OfflineBrain, PrivacySanitizer


def _host(brain=True, terms=("ProjetoX",)):
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel peer offline",
                 links=[])
    b = OfflineBrain(index=idx, sanitizer=PrivacySanitizer(
        private_terms=list(terms))) if brain else None
    return HostContract.from_index(idx, host="aegis", brain=b)


def _call(host, **req):
    return host.handle({"version": 1, **req})


def _learn(host, title, body, source, now):
    reply = _call(host, op="learn", title=title, body=body,
                  source=source, now=now)
    assert reply["ok"] is True, reply
    return reply["result"]["cache_id"]


def test_search_hit_no_body_then_open_cache_journey():
    host = _host()
    doc = _learn(host, "Magma", "magma vulcao lava basalto",
                 "p1", 1000)
    _learn(host, "Oceano", "oceano mar onda sal", "p2", 1000)
    reply = _call(host, op="cache_search",
                  query="vulcao magma", now=2000)
    assert reply["ok"] is True, reply
    result = reply["result"]
    assert result["blocked"] is False
    assert [h["cache_id"] for h in result["hits"]] == [doc]
    hit = result["hits"][0]
    assert hit["title"] == "Magma"
    assert hit["source"] == "host:p1"
    assert hit["score"] > 0 and hit["flagged_count"] == 0
    assert "body" not in hit
    opened = _call(host, op="open_cache", cache_id=doc,
                   now=2000)
    assert opened["result"]["body"] == \
        "magma vulcao lava basalto"


def test_search_miss_never_arms_queues_or_egresses():
    host = _host()
    _learn(host, "Magma", "magma vulcao lava", "p1", 1000)
    calls = []
    host.brain.arms.append(Arm(
        "rede", "online",
        lambda q: calls.append(q) or "resposta rede"))
    host.brain.online = True
    reply = _call(host, op="cache_search",
                  query="fotossintese clorofila", now=2000)
    assert reply["result"]["hits"] == []
    assert reply["result"]["blocked"] is False
    assert calls == []
    assert host.brain.pending == []
    assert host.brain.outbound == []
    # Reuso medido: consulta permitida conta hit/miss.
    assert host.brain.cache.stats()["queries"] == 1


def test_search_blocked_query_no_oracle_no_echo_no_stats():
    host = _host()
    _learn(host, "Magma", "magma vulcao lava", "p1", 1000)
    stats_before = host.brain.cache.stats()
    reply = _call(host, op="cache_search",
                  query="magma senha: abc12345", now=2000)
    assert reply["ok"] is True
    result = reply["result"]
    assert result["hits"] == [] and result["blocked"] is True
    assert "abc12345" not in json.dumps(reply)
    assert host.brain.cache.stats() == stats_before
    assert host.brain.pending == [] and host.brain.outbound == []


def test_search_private_term_redacted_and_hits_resanitized():
    host = _host(terms=())
    _learn(host, "Nota ProjetoX",
           "magma vulcao magma vulcao lava ProjetoX",
           "p1", 1000)
    host.brain.sanitizer = PrivacySanitizer(
        private_terms=["ProjetoX"])
    reply = _call(host, op="cache_search",
                  query="ProjetoX magma vulcao", now=2000)
    assert reply["ok"] is True
    dumped = json.dumps(reply)
    assert "ProjetoX" not in dumped
    result = reply["result"]
    assert result["redactions"] == ["termo_privado"]
    assert len(result["hits"]) == 1
    assert result["hits"][0]["title"] == "Nota [redigido]"


def test_search_expired_omitted_and_limit_bounded():
    host = _host()
    _learn(host, "Magma", "magma vulcao lava", "p1", 1000)
    ttl = host.brain.cache.ttl
    reply = _call(host, op="cache_search", query="magma vulcao",
                  now=1000 + ttl + 1)
    assert reply["result"]["hits"] == []
    assert len(host.brain.cache._docs) == 1  # nao poda


def test_search_invalid_and_brain_unavailable_fail_closed():
    host = _host()
    _learn(host, "Magma", "magma vulcao lava", "p1", 1000)
    stats_before = host.brain.cache.stats()
    for req in ({"query": 1}, {"query": "x" * 2001},
                {"query": "magma", "now": "x"},
                {"query": "magma", "now": -1},
                {"query": "magma", "limit": 0},
                {"query": "magma", "limit": 21},
                {"query": "magma", "limit": True}):
        reply = _call(host, op="cache_search", **req)
        assert reply["ok"] is False, req
    assert _call(host, op="cache_search", query="magma",
                 bogus=1)["ok"] is False
    assert host.brain.cache.stats() == stats_before
    no_brain = _host(brain=False)
    reply = _call(no_brain, op="cache_search", query="magma")
    assert reply["ok"] is False
    assert reply["error"]["code"] == "brain_unavailable"
    schema = contract_schema()
    assert schema["ops"]["cache_search"] == {
        "fields": ["limit", "now", "query"],
        "required": ["query"]}
    assert any("cache_search" in g
               for g in schema["guarantees"])
