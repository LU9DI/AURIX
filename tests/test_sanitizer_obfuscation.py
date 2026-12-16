"""Ofuscacao de codificacao/Unicode nao escapa da sanitizacao.

Os padroes casavam so texto cru: fullwidth, homoglifo, marca
combinante, entidade HTML, percent-encoding e letras espacadas
levavam credencial/PII inteiros p/ braco, cache e host (que
decodifica do outro lado), e termo privado sem acento/com
espaco duplo/hifen vazava. Agora copia normalizada so p/
deteccao bloqueia o ofuscado fail-closed sem eco, e termo
privado casa variantes de acento/separador e redige. Controles
benignos (password is required, sha publico, % literal) seguem
passando -- bloqueio novo e' so do que a passada crua nao viu.
Segredos aqui sao ficticios.
"""
import json

import pytest

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract
from aurix.offline_brain import Arm, OfflineBrain, PrivacySanitizer

SECRET = "FakeSecret123"
OBFUSCATED = [
    "ｐａｓｓｗｏｒｄ＝" + SECRET,          # fullwidth
    "pаssword=" + SECRET,                    # homoglifo cirilico
    "pass\u0301word=" + SECRET,              # marca combinante
    "%70assword=" + SECRET,                  # percent-encoding
    "password%253D" + SECRET,                # dupla codificacao
    "senha&#58;" + SECRET,                   # entidade HTML
    "bearer&#32;" + SECRET + "456",
    "ｓｋ-abcdefgh12345678",                 # token fullwidth
    "p a s s w o r d = " + SECRET,           # letras espacadas
    "contato joao&#64;exemplo.com redes",    # email entidade
    "contato joao%40exemplo.com redes",      # email percent
    # 2a ocorrencia ofuscada ao lado de uma crua ja redigida:
    "email a@b.com e joao%40exemplo.com redes",
]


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
        sanitizer=PrivacySanitizer(
            private_terms=["ProjetoX", "José Almeida"]))
    return HostContract.from_index(idx, host="aegis",
                                   brain=brain), calls


def _call(host, **req):
    return host.handle({"version": 1, **req})


@pytest.mark.parametrize("query", OBFUSCATED)
def test_obfuscated_query_blocked_without_echo(query):
    host, _ = _host()
    reply = _call(host, op="sanitize_query",
                  query="busca " + query + " publico")
    assert reply["ok"] is True
    assert reply["result"]["allowed"] is False
    assert reply["result"]["query"] is None
    dumped = json.dumps(reply)
    assert SECRET not in dumped and "joao" not in dumped


@pytest.mark.parametrize("query", OBFUSCATED)
def test_obfuscated_ask_never_reaches_arm_queue_or_outbound(query):
    host, calls = _host(online=True)
    reply = _call(host, op="ask",
                  query="busca " + query + " publico", now=1000)
    assert reply["ok"] is True
    assert calls == []
    assert host.brain.pending == []
    assert host.brain.outbound == []
    assert SECRET not in json.dumps(reply)


@pytest.mark.parametrize("body", OBFUSCATED)
def test_obfuscated_learn_and_sanitize_content_refused(body):
    host, _ = _host()
    before = _call(host, op="cache_stats")["result"]["cache"]
    learn = _call(host, op="learn", title="Guia redes",
                  body="guia " + body + " redes peer",
                  source="pagina", now=1000)
    assert learn["ok"] is False
    assert SECRET not in json.dumps(learn)
    assert _call(host, op="cache_stats")["result"]["cache"] == before
    clean = _call(host, op="sanitize_content",
                  text="guia " + body + " redes peer")
    assert clean["ok"] is False
    assert SECRET not in json.dumps(clean)


def test_obfuscated_cache_search_blocked_no_oracle():
    host, _ = _host()
    learned = _call(host, op="learn", title="Redes peer",
                    body="redes peer distribuidas offline guia",
                    source="pagina", now=1000)
    assert learned["ok"] is True
    reply = _call(host, op="cache_search",
                  query="redes ｐａｓｓｗｏｒｄ＝" + SECRET,
                  now=1000)
    assert reply["ok"] is True
    assert reply["result"]["hits"] == []
    assert SECRET not in json.dumps(reply)


@pytest.mark.parametrize("query", [
    "falar com Jose Almeida amanha redes",
    "falar com JOSÉ  ALMEIDA amanha redes",
    "falar com José-Almeida amanha redes",
    "falar com José_Almeida amanha redes",
])
def test_private_term_accent_separator_variants_redacted(query):
    host, _ = _host()
    reply = _call(host, op="sanitize_query", query=query)
    result = reply["result"]
    assert result["allowed"] is True
    assert "[redigido]" in result["query"]
    assert "Almeida" not in json.dumps(reply)
    assert "termo_privado" in result["redactions"]


@pytest.mark.parametrize("query", [
    "password is required for login",
    "password manager best practices guide",
    "senha obrigatoria para entrar no sistema",
    "desconto de 50%25 hoje na loja virtual",
    "sha256 " + "a" * 64 + " checksum publico",
    "git commit " + "b" * 40 + " historico publico",
    "o que e token authentication em APIs",
    "token expired error handling guide",
    "receita de bolo de cenoura com cobertura",
    "configuração de rede peer offline passo a passo",
])
def test_benign_controls_still_allowed(query):
    verdict = PrivacySanitizer().sanitize(query)
    assert verdict["allowed"] is True, verdict
    assert verdict["query"] is not None


def test_giant_word_and_spaced_text_do_not_hang_sanitizer():
    # Regressao DoS: regex de email sem limite era quadratico em
    # palavra gigante; copia joined de texto espacado criava uma.
    import time
    sanitizer = PrivacySanitizer(private_terms=["José Almeida"])
    for text in ("abcdefgh" * 2500, "a b c d e f g h " * 1250,
                 "9" * 20000, "conteudo publico redes " * 900):
        start = time.monotonic()
        sanitizer.sanitize_content_report(text, max_chars=100000)
        assert time.monotonic() - start < 5


def test_plain_pii_still_redacted_not_blocked():
    verdict = PrivacySanitizer().sanitize(
        "contato joao@exemplo.com sobre redes peer")
    assert verdict["allowed"] is True
    assert verdict["query"] == "contato [redigido] sobre redes peer"
