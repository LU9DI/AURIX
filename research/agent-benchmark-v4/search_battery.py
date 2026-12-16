"""Bateria fixa de igualdade/custo de search_text (ciclo 25, pre-registrada).

Rodadas identicas de queries sobre a arvore real; imprime hash dos
resultados (path/line/text, ordem incluida) e tempo por rodada.
Igualdade = hash identico antes/depois da otimizacao.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from aurix.tools.workspace import search_text  # noqa: E402

QUERIES = [
    ("cache", 30), ("AURIX_CACHE_", 60), ("getenv", 60),
    ("bloqueado", 30), ("provider", 100), ("ttl", 30),
    ("MotorQuanticoInexistente", 30), ("class ", 60),
    ("memória", 30), ("MEMORY_BACKEND", 30), ("searxng", 30),
    ("def search_text", 30), ("sqlite", 60), ("ollama", 60),
    ("AURIX_RAG_", 30), ("context", 100), ("research", 60),
    ("offline", 60), ("telemetry", 30), ("peer", 60),
]


def main() -> int:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    for r in range(rounds):
        start = time.perf_counter()
        results = [search_text(ROOT, q, limit=lim) for q, lim in QUERIES]
        elapsed = time.perf_counter() - start
        digest = hashlib.sha256(
            json.dumps(results, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()[:16]
        total = sum(len(x) for x in results)
        print(f"round {r} seconds={elapsed:.3f} hits={total} hash={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
