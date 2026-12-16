"""learn() sanitiza ANTES de aprender/persistir (2026-12-15).

Regressao: learn so bloqueava credencial crua; PII, hex longo,
termo privado e credencial partida por zero-width/campos
persistiam verbatim (tokens, snapshot, indice). Agora PII/hex/
termo privado sao redigidos antes de persistir e credencial
recusa o conteudo inteiro (fail-closed, sem eco, atomico).
"""
import hashlib
import json

import pytest

from aurix.content_index import ContentIndex
from aurix.offline_brain import (Arm, OfflineBrain, PrivacySanitizer,
                                SemanticCache)

# (kwargs extras, fragmentos que nao podem persistir)
REDACTED = [
    ({"body": "magma contato joao.silva@exemplo.com vulcao"},
     ["joao", "silva", "exemplo"]),
    ({"title": "Magma joao . silva @ exemplo . com"},
     ["joao", "silva"]),
    ({"body": "magma cpf 123.456.789-09 vulcao"}, ["123", "456"]),
    ({"body": "magma cnpj 12.345.678/0001-95 vulcao"}, ["345", "678"]),
    ({"body": "magma telefone 11 98765-4321 vulcao"},
     ["98765", "4321"]),
    ({"body": "magma cartao 4111 1111 1111 1111 vulcao"}, ["4111"]),
    ({"body": "magma segredo " + "ab12" * 8 + " vulcao"},
     ["ab12" * 8]),
    ({"source": "contato joao@exemplo.com"}, ["joao", "exemplo"]),
]

CREDENTIALS = [
    ({"body": "magma senha=abc123xyz vulcao"}, "abc123xyz"),
    ({"body": "magma sk\u200b-abcdefgh12345678 vulcao"},
     "abcdefgh12345678"),
    ({"body": "magma senha\u200b=abc123xyz vulcao"}, "abc123xyz"),
    ({"body": "magma bearer " + "abcd" * 4 + "12345678 vulcao"},
     "abcd" * 4),
    ({"body": "magma eyJabcdefgh.ijklmnopqrst.uvwxyz1234 vulcao"},
     "eyJabcdefgh"),
    ({"source": "https://usuario:pass1234@exemplo.com/x"},
     "pass1234"),
    # Partida entre campos: fronteira nao e esconderijo.
    ({"title": "senha=", "body": "abc123xyz magma vulcao"},
     "abc123xyz"),
    ({"title": "contato joao@",
      "body": "exemplo.com magma vulcao"}, "joao"),
]


def _learn(cache, **over):
    kw = {"title": "Magma", "body": "magma vulcao lava erupcao",
          "source": "s", "now": 100}
    kw.update(over)
    return cache.learn(**kw)


@pytest.mark.parametrize("over,fragments", REDACTED)
def test_sensitive_content_redacted_before_persist(over, fragments):
    cache = SemanticCache()
    doc = _learn(cache, **over)
    snapshot = json.dumps(cache.export_state())
    for fragment in fragments:
        assert fragment not in snapshot
        assert fragment not in cache._docs[doc]["tokens"]
    assert "[redigido]" in snapshot
    # Forma sanitizada restaura identica (id confere).
    restored = SemanticCache.import_state(json.loads(snapshot))
    assert list(restored._docs) == [doc]


@pytest.mark.parametrize("over,secret", CREDENTIALS)
def test_credential_refused_atomically_without_echo(over, secret):
    cache = SemanticCache()
    _learn(cache)
    before = (cache.stats(), json.dumps(cache.export_state()))
    with pytest.raises(ValueError) as exc:
        _learn(cache, now=200, **over)
    assert secret not in str(exc.value)
    assert (cache.stats(),
            json.dumps(cache.export_state())) == before


def test_private_term_redacted_via_sanitizer():
    cache = SemanticCache()
    doc = _learn(cache, body="magma ProjetoAurora vulcao lava",
                 sanitizer=PrivacySanitizer(
                     private_terms=["ProjetoAurora"]))
    assert "projetoaurora" not in json.dumps(
        cache.export_state()).lower()
    assert "projetoaurora" not in cache._docs[doc]["tokens"]


def test_clean_content_and_public_sha_still_learn():
    cache = SemanticCache()
    sha = "a1" * 20
    doc = _learn(cache, body=f"git commit {sha} magma "
                             f"como trocar senha esquecida")
    assert sha in cache._docs[doc]["body"]
    assert cache.search("senha esquecida magma", now=100)


def test_import_rejects_unsanitized_snapshot():
    cache = SemanticCache()
    _learn(cache)
    for body in ("magma joao@exemplo.com vulcao",
                 "magma senha=abc123xyz vulcao",
                 "magma ProjetoAurora vulcao"):
        state = json.loads(json.dumps(cache.export_state()))
        doc = state["docs"][0]
        doc["body"] = body
        # Id recalculado pelo atacante nao salva: re-sanitizar
        # muda o conteudo (ou recusa) e o id nao confere.
        doc["id"] = hashlib.sha256(
            f"{doc['source']}\x00{doc['title']}\x00{body}"
            .encode()).hexdigest()[:16]
        with pytest.raises(ValueError):
            SemanticCache.import_state(
                state, sanitizer=PrivacySanitizer(
                    private_terms=["ProjetoAurora"]))


def test_brain_learns_only_sanitized_into_cache_and_index():
    idx = ContentIndex()
    arm = Arm("busca", "online", lambda q: (
        "<p>magma vulcao contato joao@exemplo.com "
        "ProjetoAurora lava erupcao rocha</p>"))
    brain = OfflineBrain(
        index=idx, arms=[arm], online=True,
        sanitizer=PrivacySanitizer(private_terms=["ProjetoAurora"]))
    reply = brain.ask("magma vulcao", now=100)
    assert reply["status"] == "ok"
    persisted = json.dumps(brain.snapshot_state()).lower() + \
        json.dumps(idx.get("aprendido", "doc-1")).lower()
    assert "joao" not in persisted
    assert "projetoaurora" not in persisted
    assert "joao" not in reply["answer"]


def test_brain_credential_content_not_learned():
    arm = Arm("busca", "online",
              lambda q: "<p>magma senha=abc123xyz vulcao</p>")
    brain = OfflineBrain(arms=[arm], online=True)
    reply = brain.ask("magma vulcao", now=100)
    assert reply["status"] == "bloqueado_privacidade"
    assert "abc123xyz" not in json.dumps(reply)
    assert len(brain.cache) == 0
    assert brain.cache.stats()["learned"] == 0
