"""Feedback sanitiza ANTES de virar alias (2026-12-15).

Regressao: feedback util so bloqueava credencial crua; fragmento
de PII (email/CPF/telefone/cartao), hex longo e credencial partida
por zero-width viravam alias e persistiam no snapshot. Agora
qualquer deteccao recusa o feedback inteiro (fail-closed), sem
ecoar segredo e sem tocar alias/rebaixamento/stats.
"""
import json

import pytest

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract
from aurix.offline_brain import (OfflineBrain, PrivacySanitizer,
                                SemanticCache)

# (consulta, fragmentos que nao podem aparecer em alias/erro/snapshot)
SENSITIVE = [
    ("magma contato joao.silva@exemplo.com",
     ["joao", "silva", "exemplo"]),
    ("magma contato joao . silva @ exemplo . com", ["joao", "silva"]),
    ("magma cpf 123.456.789-09", ["123", "456", "789"]),
    ("magma documento 12345678909", ["12345678909"]),
    ("magma cnpj 12.345.678/0001-95", ["345", "678", "0001"]),
    ("magma telefone 11 98765-4321", ["98765", "4321"]),
    ("magma cartao 4111 1111 1111 1111", ["4111"]),
    ("magma segredo " + "ab12" * 8, ["ab12" * 8]),
    ("magma segredo " + "cd34" * 10, ["cd34" * 10]),
    ("magma sk\u200b-abcdefgh12345678", ["abcdefgh12345678"]),
    ("magma senha\u200b=abc123xyz", ["abc123xyz"]),
    ("magma senha=abc123xyz", ["abc123xyz"]),
    ("magma token abc123xyz", ["abc123xyz"]),
    ("magma bearer abcdefgh12345678", ["abcdefgh12345678"]),
    ("magma ghp_abcdefgh12345678", ["abcdefgh12345678"]),
    ("magma https://usuario:pass1234@exemplo.com/x",
     ["usuario", "pass1234"]),
    ("magma eyJabcdefgh.ijklmnopqrst.uvwxyz1234",
     ["eyJabcdefgh", "ijklmnopqrst"]),
]


def _cache():
    cache = SemanticCache()
    doc = cache.learn(title="Magma", source="s", now=100,
                      body="magma vulcao lava erupcao rocha")
    assert cache.feedback(doc, "pedra derretida", useful=True)
    assert cache.feedback(doc, "magma vulcao", useful=False)
    return cache, doc


@pytest.mark.parametrize("query,fragments", SENSITIVE)
def test_sensitive_feedback_never_becomes_alias(query, fragments):
    cache, doc = _cache()
    before_alias = dict(cache._docs[doc]["alias"])
    before_stats = cache.stats()
    with pytest.raises(ValueError) as exc:
        cache.feedback(doc, query, useful=True)
    # Fail-closed atomico: alias, rebaixamento e stats intactos.
    assert dict(cache._docs[doc]["alias"]) == before_alias
    assert cache._docs[doc]["demoted"] == 1
    assert cache.stats() == before_stats
    snapshot = json.dumps(cache.export_state())
    for fragment in fragments:
        assert fragment not in str(exc.value)
        assert fragment not in snapshot


def test_clean_feedback_still_learns_and_undemotes():
    cache, doc = _cache()
    # Mencionar o tema sem valor sensivel nao bloqueia.
    assert cache.feedback(doc, "como trocar senha esquecida",
                          useful=True)
    assert cache._docs[doc]["demoted"] == 0
    assert "esquecida" in cache._docs[doc]["alias"]
    assert cache.stats()["feedback_positive"] == 2


def test_private_term_refused_via_sanitizer():
    cache, doc = _cache()
    sanitizer = PrivacySanitizer(private_terms=["ProjetoAurora"])
    with pytest.raises(ValueError):
        cache.feedback(doc, "magma projetoaurora interno",
                       useful=True, sanitizer=sanitizer)
    assert "projetoaurora" not in json.dumps(cache.export_state())


def test_negative_feedback_learns_nothing():
    cache, doc = _cache()
    assert cache.feedback(doc, "senha=abc123xyz", useful=False)
    assert "abc123xyz" not in json.dumps(cache.export_state())
    assert cache._docs[doc]["demoted"] == 2


def test_import_rejects_long_hex_alias_roundtrip_clean_ok():
    cache, doc = _cache()
    state = json.loads(json.dumps(cache.export_state()))
    restored = SemanticCache.import_state(
        json.loads(json.dumps(state)))
    assert dict(restored._docs[doc]["alias"]) == \
        dict(cache._docs[doc]["alias"])
    state["docs"][0]["alias"] = {"ab12" * 8: 1}
    with pytest.raises(ValueError):
        SemanticCache.import_state(state)


def test_host_feedback_uses_brain_sanitizer():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer", body="conteudo local",
                 links=[])
    brain = OfflineBrain(
        index=idx,
        sanitizer=PrivacySanitizer(private_terms=["ProjetoAurora"]))
    doc = brain.cache.learn(title="Magma", source="s", now=100,
                            body="magma vulcao lava erupcao")
    host = HostContract.from_index(idx, host="aegis", brain=brain)
    reply = host.handle({
        "version": 1, "op": "feedback", "doc_id": doc,
        "query": "magma projetoaurora joao@exemplo.com",
        "useful": True})
    assert not reply["ok"]
    snapshot = json.dumps(brain.cache.export_state())
    assert "projetoaurora" not in snapshot
    assert "joao" not in snapshot
    assert brain.cache.stats()["feedback_positive"] == 0
