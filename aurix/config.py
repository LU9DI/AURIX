import os
from pathlib import Path

from dotenv import load_dotenv

# A workspace is untrusted input: a planted ``.env`` in the current directory
# must not silently grant execution or network authority (AURIX_REA_BIN,
# AURIX_WEB_ALLOWED_DOMAINS, AURIX_PEER_PROVIDERS, provider base URLs, ...).
# Only an operator-explicit env file is loaded.
_env_file = os.getenv("AURIX_ENV_FILE", "").strip()
if _env_file:
    load_dotenv(_env_file)


def get_workspace() -> Path:
    return Path(os.getenv("AURIX_WORKSPACE", ".")).expanduser().resolve()


def get_env_int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(low, min(value, high))


def get_max_steps() -> int:
    return get_env_int("AURIX_MAX_STEPS", 6, 1, 20)
