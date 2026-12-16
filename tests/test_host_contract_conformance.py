"""Fixture dourada de conformidade do contrato de host v1.

Sequencia exata (docs/host-contract-v1-conformance.json) p/ um
host como o AEGIS testar contra o contrato sem compartilhar
codigo: sanitize_query -> learn -> ask consentido -> open_cache
-> feedback -> cache_stats -> cache_list -> cache_search
(hit + credencial bloqueada sem eco/oraculo) -> mismatch recusado ->
invalidate_cache -> cache_stats -> not_found -> unknown_op.
Envelope mudou = teste quebra p/ revisao manual; a fixture
nunca e regenerada automaticamente.
"""
import json
from pathlib import Path

from aurix.content_index import ContentIndex
from aurix.host_contract import CONTRACT_VERSION, HostContract
from aurix.offline_brain import OfflineBrain, PrivacySanitizer

_FIXTURE = (Path(__file__).resolve().parent.parent / "docs"
            / "host-contract-v1-conformance.json")


def _substitute(value, captured):
    if isinstance(value, str) and value.startswith("$"):
        return captured[value[1:]]
    if isinstance(value, dict):
        return {k: _substitute(v, captured)
                for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v, captured) for v in value]
    return value


def test_golden_conformance_sequence_exact_envelopes():
    fixture = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    assert fixture["contract_version"] == CONTRACT_VERSION
    setup = fixture["setup"]
    idx = ContentIndex()
    for doc in setup["docs"]:
        idx.register(doc["source"], doc["id"], title=doc["title"],
                     body=doc["body"], links=doc["links"])
    brain = OfflineBrain(
        index=idx, sanitizer=PrivacySanitizer(
            private_terms=setup["private_terms"]))
    host = HostContract.from_index(idx, host=setup["host"],
                                   brain=brain)
    captured = {}
    for step in fixture["steps"]:
        reply = host.handle(_substitute(step["request"], captured))
        assert reply == step["expect"], step["name"]
        for term in setup["private_terms"]:
            assert term not in json.dumps(reply), step["name"]
        assert "hunter2secreta" not in json.dumps(reply), \
            step["name"]
        for name, dotted in step.get("capture", {}).items():
            value = reply
            for part in dotted.split("."):
                value = value[part]
            captured[name] = value
    # Cobertura minima da jornada AEGIS/cache/sanitizacao.
    ops = [s["request"]["op"] for s in fixture["steps"]]
    assert ops == ["sanitize_query", "learn", "ask", "open_cache",
                   "feedback", "cache_stats", "cache_list",
                   "cache_search", "cache_search", "ask",
                   "invalidate_cache", "cache_stats",
                   "open_cache", "bogus"]
    assert brain.outbound == [] and brain.pending == []
