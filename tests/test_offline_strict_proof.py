"""Offline estrito provado: AURIX_OFFLINE=1 + contadores de
socket/DNS em todos os chokepoints reais de rede. Nenhuma
tentativa externa pode acontecer (guard antes de DNS/socket),
e braco online real (SearXNG remoto) vira fila sanitizada,
nunca excecao nem saida. Loopback continua permitido por
desenho (modelo local) -- aqui so o guard e exercitado, sem
conexao real."""
import json
import socket

import pytest

from aurix.collaboration import consult_other_ais
from aurix.offline import assert_network_allowed
from aurix.offline_brain import Arm, OfflineBrain
from aurix.providers._http import post_json_bounded
from aurix.providers.factory import create_provider
from aurix.research import SearxResearchAdapter, fetch_authorized_public_url


@pytest.fixture()
def no_network(monkeypatch):
    """Conta e bloqueia qualquer DNS/socket; retorna a lista."""
    attempts = []

    def blocked(name):
        def _raise(*args, **kwargs):
            attempts.append(name)
            raise AssertionError(f"network attempt via {name}")
        return _raise

    monkeypatch.setenv("AURIX_OFFLINE", "1")
    monkeypatch.setattr(socket, "getaddrinfo", blocked("getaddrinfo"))
    monkeypatch.setattr(socket, "create_connection",
                        blocked("create_connection"))
    monkeypatch.setattr(socket.socket, "connect", blocked("connect"))
    monkeypatch.setattr(socket.socket, "connect_ex",
                        blocked("connect_ex"))
    return attempts


def test_all_real_chokepoints_block_before_socket(no_network,
                                                   monkeypatch):
    with pytest.raises(PermissionError):
        post_json_bounded("https://api.example.com/v1/chat",
                          json_body={}, timeout=2)
    monkeypatch.setenv("AURIX_BASE_URL", "https://api.example.com/v1")
    with pytest.raises(PermissionError):
        create_provider("openai-compatible")
    with pytest.raises(PermissionError):
        SearxResearchAdapter("https://search.example.com",
                             fetch_pages=False)("rio azul")
    # SearXNG loopback e permitido, mas buscar paginas de
    # resultado (rede externa) nao:
    with pytest.raises(PermissionError):
        SearxResearchAdapter("http://127.0.0.1:8888",
                             fetch_pages=True)("rio azul")
    with pytest.raises(PermissionError):
        fetch_authorized_public_url(
            "https://docs.example.com/page",
            allowed_domains=["docs.example.com"])
    # Loopback segue permitido pelo guard (modelo local):
    assert_network_allowed("http://127.0.0.1:11434/api/chat")
    assert_network_allowed("http://[::1]:11434/api/chat")
    assert no_network == []


def test_remote_peer_never_contacted_and_env_url_not_inherited(
        no_network, monkeypatch):
    monkeypatch.setenv("AURIX_BASE_URL", "https://api.example.com")
    monkeypatch.setenv("AURIX_PEER_PROVIDERS", json.dumps([
        {"name": "remoto", "provider": "openai-compatible",
         "base_url": "https://api.example.com/v1"}]))
    result = consult_other_ais("pergunta qualquer")
    assert result["status"] == "offline_blocked"
    assert result["offline_blocked"] == ["remoto"]
    assert no_network == []


def test_brain_online_arm_real_search_blocked_and_queued(no_network):
    """Cerebro/braco: brain online + braco de busca real remoto
    sob offline estrito = braco_indisponivel + fila sanitizada,
    zero socket, sem eco de erro."""
    arm = Arm("busca", "online",
              SearxResearchAdapter("https://search.example.com",
                                   fetch_pages=False))
    brain = OfflineBrain(arms=[arm], online=True)
    result = brain.ask("rio azul profundo", now=1000)
    assert result["status"] == "braco_indisponivel"
    assert result["outbound"] is True
    assert brain.pending == ["rio azul profundo"]
    assert arm.activations == 1
    assert no_network == []
    # Retry no flush sob o mesmo offline: continua na fila,
    # sem duplicar e sem socket.
    flushed = brain.flush_pending(now=1001)
    assert [r["status"] for r in flushed] == ["braco_indisponivel"]
    assert brain.pending == ["rio azul profundo"]
    assert no_network == []


def test_arm_failure_contained_and_retry_succeeds(monkeypatch):
    monkeypatch.delenv("AURIX_OFFLINE", raising=False)
    state = {"fail": True}

    def flaky(query):
        if state["fail"]:
            raise RuntimeError("boom senha=fixture-secreta")
        return f"<p>{query} resposta util</p>"

    brain = OfflineBrain(arms=[Arm("busca", "online", flaky)],
                         online=True)
    result = brain.ask("lago verde", now=1000)
    assert result["status"] == "braco_indisponivel"
    assert "fixture-secreta" not in json.dumps(result)
    assert brain.pending == ["lago verde"]
    state["fail"] = False
    flushed = brain.flush_pending(now=1001)
    assert [r["status"] for r in flushed] == ["ok"]
    assert brain.pending == []
    # Aprendeu: proxima pergunta responde local, sem braco.
    again = brain.ask("lago verde", now=1002)
    assert again["status"] == "ok" and again["outbound"] is False


def test_local_arm_failure_falls_through(monkeypatch):
    monkeypatch.delenv("AURIX_OFFLINE", raising=False)

    def broken(query):
        raise RuntimeError("ferramenta local quebrada")

    brain = OfflineBrain(
        arms=[Arm("quebrado", "local", broken),
              Arm("ok", "local",
                  lambda q: f"<p>{q} resposta local</p>")],
        online=False)
    result = brain.ask("montanha alta", now=1000)
    assert result["status"] == "ok"
    assert result["origin"] == "braco_local"
    assert result["outbound"] is False
