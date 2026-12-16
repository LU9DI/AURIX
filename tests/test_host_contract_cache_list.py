"""cache_list: biblioteca aprendida p/ o host gerir, sem corpo.

Fecha o loop AEGIS/cache: host lista o que aprendeu offline,
abre (open_cache) e invalida pelo cache_id listado -- antes so
stats e invalidate por id ja conhecido. Titulo/fonte
re-sanitizados na leitura igual open_cache; expirado fora;
credencial exclui sem eco; sem mutacao nem egress.
"""
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import OfflineBrain, PrivacySanitizer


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


def test_list_order_pagination_and_manage_journey():
    host = _host()
    old = _learn(host, "Magma", "magma vulcao lava", "p1", 1000)
    new = _learn(host, "Basalto", "basalto rocha pedra", "p2", 2000)
    reply = _call(host, op="cache_list", now=3000)
    assert reply["ok"] is True
    result = reply["result"]
    assert result["total"] == 2
    assert [d["cache_id"] for d in result["docs"]] == [new, old]
    assert all("body" not in d for d in result["docs"])
    assert result["docs"][0] == {
        "cache_id": new, "title": "Basalto",
        "source": "host:p2", "learned_at": 2000,
        "flagged_count": 0}
    page = _call(host, op="cache_list", now=3000, limit=1,
                 offset=1)["result"]
    assert [d["cache_id"] for d in page["docs"]] == [old]
    assert page["total"] == 2
    # Jornada do host: invalida pelo id listado, some da lista.
    assert _call(host, op="invalidate_cache",
                 doc_id=new)["ok"] is True
    after = _call(host, op="cache_list", now=3000)["result"]
    assert [d["cache_id"] for d in after["docs"]] == [old]


def test_list_resanitizes_newly_private_and_excludes_credential():
    host = _host(terms=())
    _learn(host, "Nota ProjetoX", "magma vulcao lava",
           "ProjetoX-pagina", 1000)
    # Doc plantado fora do learn com credencial no corpo.
    host.brain.cache._docs["plantado"] = {
        "id": "plantado", "title": "plantado",
        "body": "senha: abc12345", "source": "host:x",
        "learned_at": 1500, "tokens": {}, "alias": {},
        "demoted": 0}
    host.brain.sanitizer = PrivacySanitizer(
        private_terms=["ProjetoX"])
    reply = _call(host, op="cache_list", now=2000)
    assert reply["ok"] is True
    dumped = json.dumps(reply)
    assert "ProjetoX" not in dumped
    assert "abc12345" not in dumped
    docs = reply["result"]["docs"]
    assert len(docs) == 1
    assert docs[0]["title"] == "Nota [redigido]"
    assert docs[0]["source"] == "host:[redigido]-pagina"


def test_list_expired_omitted_without_mutation_or_egress():
    host = _host()
    _learn(host, "Magma", "magma vulcao lava", "p1", 1000)
    stats_before = host.brain.cache.stats()
    ttl = host.brain.cache.ttl
    reply = _call(host, op="cache_list", now=1000 + ttl + 1)
    assert reply["result"] == {"docs": [], "total": 0,
                                "offset": 0, "limit": 50}
    # Leitura nao poda nem conta: doc segue p/ expire explicito.
    assert host.brain.cache.stats() == stats_before
    assert host.brain.pending == [] and host.brain.outbound == []
    assert host.brain.online is False


def test_list_invalid_and_brain_unavailable_fail_closed():
    host = _host()
    _learn(host, "Magma", "magma vulcao lava", "p1", 1000)
    for req in ({"now": "x"}, {"now": -1}, {"now": 2000,
                "limit": 0}, {"now": 2000, "limit": 101},
                {"now": 2000, "limit": True},
                {"now": 2000, "offset": -1},
                {"now": 2000, "offset": 1.5}):
        reply = _call(host, op="cache_list", **req)
        assert reply["ok"] is False, req
    assert _call(host, op="cache_list", now=2000,
                 bogus=1)["ok"] is False
    assert len(host.brain.cache._docs) == 1
    no_brain = _host(brain=False)
    reply = _call(no_brain, op="cache_list", now=2000)
    assert reply["ok"] is False
    assert reply["error"]["code"] == "brain_unavailable"
    schema = contract_schema()
    assert schema["ops"]["cache_list"] == {
        "fields": ["limit", "now", "offset"], "required": []}
    assert any("cache_list" in g for g in schema["guarantees"])
