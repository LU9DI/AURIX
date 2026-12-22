"""Semantic-search shadow mode: flag-off, lazy, fail-closed, telemetry-only.

Default OFF. When enabled, runs a candidate ranker beside the baseline and
records aggregate telemetry only. The baseline result is ALWAYS returned
unchanged: shadow can never affect ranking, promotion, or user output.
No query text or doc content is stored in telemetry.
"""

from __future__ import annotations
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Sequence

FLAG = "AURIX_SEMANTIC_SHADOW"
MAX_QUERY_CHARS = 4000
STOPWORDS = frozenset(
    "a o e de do da dos das em no na nos nas um uma uns umas para por pelo pela pelos pelas com sem que se ao aos as os como mais mas ou quando muito ja eu voce ele ela nos vos eles elas meu minha seu sua este esta isso esse essa aquele aquela the of and to in is for on with as by at an be this that it from or are was were".split()
)
_TOKEN = re.compile(r"[a-z0-9]+")


def guard_reason(query):
    """None if usable; else too_long|empty|stopwords_only. Raw length first,
    before any normalization/tokenization/encoder load. No silent truncation."""
    if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS:
        return "too_long" if isinstance(query, str) else "empty"
    norm = unicodedata.normalize("NFKD", query.lower())
    norm = "".join(c for c in norm if not unicodedata.combining(c))
    toks = _TOKEN.findall(norm)
    if not toks:
        return "empty"
    if all(t in STOPWORDS for t in toks):
        return "stopwords_only"
    # vocab_invalid minimo: so sem sinal algum p/ encoder. NAO barra OOV
    # conceitual (palavra PT valida fora do indice e justamente o resgate).
    # Barra apenas se TODOS os tokens uteis forem ruido: so digitos,
    # hash/hex longo, ou consoantes sem vogal (string aleatoria/<unk>).
    useful = [t for t in toks if t not in STOPWORDS]
    _TECH = {"html", "http", "grpc", "smtp", "snmp", "dhcp", "ipv4", "ipv6"}

    def _noise(t):
        if t in _TECH:
            return False
        if t.isdigit():
            return True
        if (
            len(t) >= 16
            and all(c in "0123456789abcdef" for c in t)
            and any(c.isdigit() for c in t)
            and any(c.isalpha() for c in t)
        ):
            return True
        if len(t) >= 4 and not any(c in "aeiouy" for c in t):
            return True
        return False

    if useful and all(_noise(t) for t in useful):
        return "vocab_invalid"
    return None


def shadow_enabled(env=None) -> bool:
    return (env if env is not None else os.environ).get(FLAG, "") == "1"


@dataclass
class ShadowTelemetry:
    runs: int = 0
    skipped_disabled: int = 0
    errors: int = 0
    would_change_top10: int = 0
    overlap_top10_total: int = 0
    latency_ms_total: float = 0.0
    loader_calls: int = 0
    skipped_guard: dict = field(default_factory=dict)

    def snapshot(self) -> dict:
        return {
            **self.__dict__,
            "mean_overlap_top10": (
                self.overlap_top10_total / self.runs if self.runs else None
            ),
            "mean_latency_ms": (
                self.latency_ms_total / self.runs if self.runs else None
            ),
        }


class SemanticShadow:
    """loader: zero-arg callable returning candidate_fn(query)->Sequence[id].
    Invoked lazily, at most once, only when flag is on. Any failure is
    fail-closed: baseline returned, error counted, loader not retried."""

    def __init__(self, loader: Callable, env=None):
        self._loader, self._env = loader, env
        self._candidate = None
        self._load_failed = False
        self.telemetry = ShadowTelemetry()

    def _ensure(self):
        if self._candidate is None and not self._load_failed:
            self.telemetry.loader_calls += 1
            try:
                self._candidate = self._loader()
                if not callable(self._candidate):
                    raise TypeError("loader must return callable")
            except Exception:
                self._load_failed = True
                self.telemetry.errors += 1
        return self._candidate

    def run(self, query: str, baseline_ids: Sequence) -> list:
        baseline = list(baseline_ids)
        if not shadow_enabled(self._env):
            self.telemetry.skipped_disabled += 1
            return baseline
        reason = guard_reason(query)
        if reason is not None:
            self.telemetry.skipped_guard[reason] = (
                self.telemetry.skipped_guard.get(reason, 0) + 1
            )
            return baseline
        cand = self._ensure()
        if cand is None:
            return baseline
        t0 = time.perf_counter()
        try:
            shadow_ids = list(cand(query))
        except Exception:
            self.telemetry.errors += 1
            return baseline
        finally:
            self.telemetry.latency_ms_total += (time.perf_counter() - t0) * 1000
        self.telemetry.runs += 1
        overlap = len(set(baseline[:10]) & set(shadow_ids[:10]))
        self.telemetry.overlap_top10_total += overlap
        if shadow_ids[:10] != baseline[:10]:
            self.telemetry.would_change_top10 += 1
        return baseline  # shadow never promotes
