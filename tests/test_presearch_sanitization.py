"""Gate pre-registrado (aceitacao antes do codigo):

1. Consulta com credencial NUNCA chega a rede (zero chamadas HTTP),
   erro nao ecoa o segredo. 2. Identificador/termo privado sai so
   redigido na URL de busca. 3. Consulta limpa passa intacta.
4. Cache aprendido: reuso medido (stats), invalidacao explicita
   por doc/fonte remove do reuso sem tocar nos demais.
"""

import json
from urllib.parse import parse_qs, urlparse

import pytest

from aurix import research
from aurix.offline_brain import PrivacySanitizer, SemanticCache

FAKE_SECRETS = [
    "senha=" + "x" * 10,
    "sk-" + "a" * 16,
    "ghp_" + "b" * 16,
    "github_pat_" + "c" * 16,
    "xoxb-" + "1" * 12,
    "AIza" + "d" * 20,
    "Bearer " + "e" * 20,
    "eyJ" + "f" * 10 + "." + "g" * 10 + "." + "h" * 10,
    "-----BEGIN RSA PRIVATE KEY-----",
    "https://user:" + "p" * 8 + "@example.org/",
]


def _adapter(monkeypatch, seen, **kwargs):
    class DummyClient:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(research.httpx, "Client",
                        lambda **kw: DummyClient())

    def fake_get_limited(client, url, **kw):
        seen.append(url)
        return (200, {"content-type": "application/json"},
                json.dumps({"results": []}).encode())

    monkeypatch.setattr(research, "_get_limited", fake_get_limited)
    return research.SearxResearchAdapter(
        "https://search.example", fetch_pages=False, **kwargs)


@pytest.mark.parametrize("secret", FAKE_SECRETS)
def test_credential_query_never_reaches_network(monkeypatch, secret):
    seen = []
    adapter = _adapter(monkeypatch, seen)
    with pytest.raises(PermissionError) as excinfo:
        adapter(f"como configurar {secret} no servidor")
    assert seen == []
    assert secret.split("=")[-1] not in str(excinfo.value)


def test_identifiers_and_private_terms_leave_only_redacted(monkeypatch):
    seen = []
    adapter = _adapter(monkeypatch, seen, private_terms=["ProjetoX"])
    adapter("clima pessoa@exemplo.com ProjetoX 123.456.789-09 hoje")
    (url,) = seen
    sent = parse_qs(urlparse(url).query)["q"][0]
    assert "pessoa@" not in sent and "ProjetoX" not in sent
    assert "123.456.789-09" not in sent and "[redigido]" in sent
    assert "clima" in sent and "hoje" in sent


def test_clean_query_passes_intact_and_empty_stays_empty(monkeypatch):
    seen = []
    adapter = _adapter(monkeypatch, seen)
    assert adapter("   ") == "" and seen == []
    adapter("rust async cancellation safety")
    sent = parse_qs(urlparse(seen[0]).query)["q"][0]
    assert sent == "rust async cancellation safety"


def test_sanitizer_blocks_new_credential_shapes():
    s = PrivacySanitizer()
    for secret in FAKE_SECRETS:
        assert not s.sanitize(f"busca {secret} agora")["allowed"], secret


def test_cache_measured_reuse_and_invalidation():
    cache = SemanticCache()
    doc = cache.learn(title="vulcao magma", body="magma vulcao lava",
                      source="braco-online:busca", now=10)
    cache.learn(title="oceano maré", body="maré oceano lua",
                source="braco-online:outra", now=10)
    assert cache.search("magma vulcao", now=11)
    assert cache.search("assunto inexistente xyz", now=11) == []
    stats = cache.stats()
    assert (stats["queries"], stats["hits"], stats["misses"]) == (2, 1, 1)
    assert stats["hit_rate"] == 0.5 and stats["learned"] == 2
    assert cache.invalidate(doc) and not cache.invalidate(doc)
    assert cache.search("magma vulcao", now=12) == []
    assert cache.invalidate_source("braco-online:outra") == 1
    assert len(cache) == 0 and cache.stats()["invalidated"] == 2
