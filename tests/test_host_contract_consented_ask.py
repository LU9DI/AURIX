"""ask vinculado ao consentimento (consented_query).

Fecha o ciclo do sanitize_query: o preview aprovado pelo
usuario e o teto do egress. Host que troca a consulta apos o
preview, ou sanitizer que mudou, recusa antes de braco online,
fila pending ou cache -- sem ecoar segredo/termo privado.
Sem o campo, ask mantem o comportamento anterior.
"""
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import Arm, OfflineBrain, PrivacySanitizer


def _host(online=False):
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel peer offline",
                 links=[])
    calls = []

    def arm_handler(query):
        calls.append(query)
        return "resultado externo sobre redes peer distribuidas"

    brain = OfflineBrain(
        index=idx, online=online,
        arms=[Arm("busca", "online", arm_handler)],
        sanitizer=PrivacySanitizer(private_terms=["ProjetoX"]))
    return HostContract.from_index(idx, host="aegis",
                                   brain=brain), calls


def _call(host, **req):
    return host.handle({"version": 1, **req})


def _preview(host, query):
    reply = _call(host, op="sanitize_query", query=query)
    assert reply["ok"] is True
    return reply["result"]


def test_consented_match_queues_exactly_preview_offline():
    host, calls = _host()
    query = "novidades do ProjetoX em redes xyzq"
    preview = _preview(host, query)
    reply = _call(host, op="ask", query=query, now=1000,
                  consented_query=preview["query"])
    assert reply["ok"] is True
    assert reply["result"]["status"] == "sem_cache_offline"
    assert host.brain.pending == [preview["query"]]
    assert "ProjetoX" not in json.dumps(host.brain.pending)
    assert calls == [] and host.brain.outbound == []


def test_swapped_query_after_consent_refused_no_egress():
    host, calls = _host(online=True)
    preview = _preview(host, "como funciona cache peer")
    reply = _call(
        host, op="ask", now=1000,
        query="novidades do ProjetoX em redes xyzq",
        consented_query=preview["query"])
    assert reply["ok"] is False
    assert reply["error"]["code"] == "invalid"
    assert "ProjetoX" not in json.dumps(reply)
    assert calls == []  # braco online nunca chamado
    assert host.brain.pending == []
    assert host.brain.outbound == []


def test_blocked_query_refused_even_with_consented_field():
    host, calls = _host(online=True)
    reply = _call(host, op="ask", now=1000,
                  query="minha senha e hunter2secret",
                  consented_query="minha senha e hunter2secret")
    assert reply["ok"] is False
    assert "hunter2secret" not in json.dumps(reply)
    assert calls == [] and host.brain.pending == []
    assert host.brain.outbound == []


def test_bad_consented_field_fail_closed_and_omission_compat():
    host, calls = _host()
    for bad in (42, None, "x" * 2001, ["q"]):
        reply = _call(host, op="ask", query="cache peer",
                      now=1000, consented_query=bad)
        assert reply["ok"] is False, bad
    assert host.brain.pending == [] and calls == []
    # Sem o campo: comportamento anterior intacto.
    reply = _call(host, op="ask",
                  query="novidades do ProjetoX em redes xyzq",
                  now=1000)
    assert reply["ok"] is True
    assert host.brain.pending and \
        "ProjetoX" not in json.dumps(host.brain.pending)


def test_schema_advertises_consent_binding():
    schema = contract_schema()
    assert schema["ops"]["ask"] == {
        "fields": ["consented_query", "now", "query"],
        "required": ["query"]}
    assert any("consented_query" in g
               for g in schema["guarantees"])
