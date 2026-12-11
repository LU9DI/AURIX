"""Provider HTTP policy tests. No network: httpx.Client is faked."""

import json
from typing import ClassVar

import pytest

from aurix.providers import _http
from aurix.providers.ollama import OllamaProvider
from aurix.providers.openai_compatible import OpenAICompatibleProvider


class _FakeResponse:
    def __init__(self, status_code=200, chunks=()):
        self.status_code = status_code
        self._chunks = list(chunks)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_bytes(self):
        yield from self._chunks


class _FakeClient:
    captured_kwargs: ClassVar[dict] = {}
    captured_request: ClassVar[dict] = {}
    response = None

    def __init__(self, **kwargs):
        type(self).captured_kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def stream(self, method, url, *, headers=None, json=None):
        type(self).captured_request = {
            "method": method,
            "url": url,
            "headers": headers,
            "json": json,
        }
        return type(self).response


@pytest.fixture
def fake_client(monkeypatch):
    _FakeClient.captured_kwargs = {}
    _FakeClient.captured_request = {}
    _FakeClient.response = None
    monkeypatch.setattr(_http.httpx, "Client", _FakeClient)
    return _FakeClient


@pytest.mark.parametrize(
    "base_url",
    [
        "http://api.example.com:11434",  # remote plain HTTP (intentional break)
        "http://192.168.1.10:11434",
        "https://user:pass@api.example.com",
        "ftp://localhost:11434",
        "localhost:11434",
        "https://api.example.com?token=abc",
        "https://api.example.com:99999",
    ],
)
def test_ollama_rejects_unsafe_base_urls(base_url):
    with pytest.raises(ValueError):
        OllamaProvider(base_url=base_url)


@pytest.mark.parametrize(
    "base_url",
    [
        "http://localhost:11434",
        "http://127.0.0.1:11434/",
        "http://[::1]:11434",
        "http://ollama.localhost:11434",
        "https://api.example.com",
    ],
)
def test_ollama_accepts_loopback_http_and_remote_https(base_url):
    assert OllamaProvider(base_url=base_url).base_url == base_url.rstrip("/")


def test_remote_http_error_message_is_uniform():
    with pytest.raises(ValueError, match="must use HTTPS"):
        OllamaProvider(base_url="http://api.example.com")
    with pytest.raises(ValueError, match="must use HTTPS"):
        OpenAICompatibleProvider(base_url="http://api.example.com/v1")


def test_ollama_generate_ignores_proxy_env_and_parses(fake_client):
    payload = {"message": {"content": "hello from ollama"}}
    fake_client.response = _FakeResponse(chunks=[json.dumps(payload).encode()])
    provider = OllamaProvider(base_url="http://localhost:11434")
    assert provider.generate("hi") == "hello from ollama"
    assert fake_client.captured_kwargs["trust_env"] is False
    assert fake_client.captured_kwargs["follow_redirects"] is False
    assert fake_client.captured_request["url"] == "http://localhost:11434/api/chat"


def test_openai_compatible_generate_ignores_proxy_env_and_parses(fake_client):
    payload = {"choices": [{"message": {"content": "hello from compatible"}}]}
    fake_client.response = _FakeResponse(chunks=[json.dumps(payload).encode()])
    provider = OpenAICompatibleProvider(
        base_url="https://api.example.com/v1", api_key="test-key"
    )
    assert provider.generate("hi") == "hello from compatible"
    assert fake_client.captured_kwargs["trust_env"] is False
    assert fake_client.captured_kwargs["follow_redirects"] is False
    assert fake_client.captured_request["headers"]["Authorization"] == "Bearer test-key"


def test_oversized_response_is_rejected_without_parsing(fake_client):
    chunk = b"x" * (1024 * 1024)
    fake_client.response = _FakeResponse(chunks=[chunk] * 5)  # 5 MiB > 4 MiB cap
    provider = OllamaProvider(base_url="http://localhost:11434")
    with pytest.raises(RuntimeError, match="exceeded the size limit"):
        provider.generate("hi")


def test_http_error_does_not_leak_response_body(fake_client):
    fake_client.response = _FakeResponse(
        status_code=401, chunks=[b'{"error": "echoed secret body"}']
    )
    provider = OpenAICompatibleProvider(
        base_url="https://api.example.com/v1", api_key="test-key"
    )
    with pytest.raises(RuntimeError, match="HTTP 401") as excinfo:
        provider.generate("hi")
    assert "secret" not in str(excinfo.value)


def test_redirect_is_not_followed_and_fails_closed(fake_client):
    fake_client.response = _FakeResponse(status_code=302, chunks=[b"{}"])
    provider = OllamaProvider(base_url="http://localhost:11434")
    with pytest.raises(RuntimeError, match="HTTP 302"):
        provider.generate("hi")
