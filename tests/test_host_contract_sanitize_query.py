"""sanitize_query: preview pre-egress puro p/ consentimento.

Host mostra o que sairia antes do ask; preview nao enfileira,
nao audita outbound, nao toca braco/rede e nunca ecoa segredo.
Usa o sanitizer do operador (termos privados inclusos), logo
preview == consulta que o ask enviaria/enfileiraria.
"""
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import OfflineBrain, PrivacySanitizer


def _host():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel peer offline",
                 links=[])
    brain = OfflineBrain(
        index=idx,
        sanitizer=PrivacySanitizer(private_terms=["ProjetoX"]))
    return HostContract.from_index(idx, host="aegis", brain=brain)


def _call(host, **req):
    return host.handle({"version": 1, **req})


def test_preview_redacts_private_term_without_echo():
    host = _host()
    reply = _call(host, op="sanitize_query",
                  query="novidades do ProjetoX em redes peer")
    assert reply["ok"] is True
    result = reply["result"]
    assert result["allowed"] is True
    assert "[redigido]" in result["query"]
    assert "ProjetoX" not in json.dumps(reply)
    assert "termo_privado" in result["redactions"]


def test_preview_is_pure_no_pending_outbound_or_state():
    host = _host()
    before = _call(host, op="state")["result"]
    assert _call(host, op="sanitize_query",
                 query="como funciona cache peer")["ok"] is True
    assert host.brain.pending == []
    assert host.brain.outbound == []
    assert host.brain.online is False
    assert _call(host, op="state")["result"] == before


def test_preview_matches_what_ask_queues_offline():
    host = _host()
    preview = _call(host, op="sanitize_query",
                    query="novidades do ProjetoX em redes peer")
    ask = _call(host, op="ask",
                query="novidades do ProjetoX em redes peer",
                now=1000)
    assert ask["result"]["status"] == "sem_cache_offline"
    assert host.brain.pending == [preview["result"]["query"]]


def test_blocked_query_returns_none_and_no_echo():
    host = _host()
    reply = _call(host, op="sanitize_query",
                  query="minha senha e hunter2secret")
    assert reply["ok"] is True
    assert reply["result"]["allowed"] is False
    assert reply["result"]["query"] is None
    assert "hunter2secret" not in json.dumps(reply)
    assert host.brain.pending == []


def test_fail_closed_without_brain_and_bad_input():
    idx = ContentIndex()
    idx.register("web", "a1", title="t", body="corpo", links=[])
    bare = HostContract.from_index(idx, host="aegis")
    reply = _call(bare, op="sanitize_query", query="oi")
    assert reply["ok"] is False
    assert reply["error"]["code"] == "brain_unavailable"
    host = _host()
    for req in ({"op": "sanitize_query"},
                {"op": "sanitize_query", "query": 42},
                {"op": "sanitize_query", "query": "x" * 2001},
                {"op": "sanitize_query", "query": "ok",
                 "online": True}):
        reply = _call(host, **req)
        assert reply["ok"] is False, req
    assert host.brain.online is False


def test_schema_advertises_op():
    schema = contract_schema()
    assert schema["ops"]["sanitize_query"] == {
        "fields": ["query"], "required": ["query"]}
    assert any("sanitize_query" in g
               for g in schema["guarantees"])
