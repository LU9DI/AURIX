import os

from aurix.providers._http import post_json_bounded, validate_provider_base_url


def _output_limit() -> int:
    try:
        return int(os.getenv("AURIX_MAX_OUTPUT_TOKENS", "2048"))
    except ValueError:
        return 2048


class OllamaProvider:
    """Minimal adapter for Ollama's local /api/chat endpoint."""

    def __init__(self, model: str | None = None, base_url: str | None = None) -> None:
        self.model = model or os.getenv("AURIX_MODEL", "qwen2.5-coder:7b")
        # Intentional behavior change: a remote Ollama endpoint over plain
        # HTTP is now refused (HTTPS or loopback only), matching the
        # OpenAI-compatible provider and the local-first safety model.
        self.base_url = validate_provider_base_url(
            base_url or os.getenv("AURIX_BASE_URL", "http://localhost:11434"),
            label="Ollama",
        )

    def generate(self, prompt: str, *, system: str = "") -> str:
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        payload = post_json_bounded(
            f"{self.base_url}/api/chat",
            json_body={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {"num_predict": max(1, min(_output_limit(), 32768))},
            },
            timeout=120.0,
        )
        try:
            return str(payload["message"]["content"])
        except (KeyError, TypeError) as exc:
            raise RuntimeError("Unexpected response from local model server") from exc
