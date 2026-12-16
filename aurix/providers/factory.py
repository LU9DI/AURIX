"""Central provider selection; the core stays independent of inference vendors."""

from __future__ import annotations

import os

from aurix.offline import assert_network_allowed
from aurix.providers.base import Provider
from aurix.providers.ngram import NgramProvider
from aurix.providers.ollama import OllamaProvider
from aurix.providers.openai_compatible import OpenAICompatibleProvider
from aurix.providers.structured import StructuredProvider


def create_provider(name: str | None = None) -> Provider:
    provider = (name or os.getenv("AURIX_PROVIDER", "ollama")).strip().lower()
    if provider == "ollama":
        local = OllamaProvider()
        assert_network_allowed(local.base_url, action="provider")
        return local
    if provider in {"openai-compatible", "openai_compatible", "compatible"}:
        compatible = OpenAICompatibleProvider()
        assert_network_allowed(compatible.base_url, action="provider")
        return compatible
    if provider in {"ngram", "cpu-ngram"}:
        return NgramProvider()
    if provider in {"structured", "cpu-structured"}:
        return StructuredProvider()
    raise ValueError(
        f"Unknown AURIX_PROVIDER={provider!r}. "
        "Supported providers: ollama, openai-compatible, ngram, structured."
    )
