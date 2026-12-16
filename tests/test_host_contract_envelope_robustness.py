"""Robustez de envelope do contrato de host v1 (2026-12-15).

Critérios pré-registrados em docs/HOST_CONTRACT_ROBUSTNESS_SLICE.md:
matriz de malformados retorna envelope ok:false com código exato,
sem exceção, sem eco e sem mudar estado (cache_stats/state,
outbound/pending vazios, nenhum braço chamado). Fixture dourada
intocada; ranking padrão segue "current" (IDF fora do padrão).
"""
import json
import sys

import pytest

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract
from aurix.offline_brain import Arm, OfflineBrain

MARKER = "marcador-ficticio-9f3k-malformado"


def _host():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel peer offline",
                 links=[])
    seen = []

    def arm_handler(query):
        seen.append(query)
        return "resposta do braco"

    brain = OfflineBrain(
        index=idx, online=True,
        arms=[Arm("busca", "online", arm_handler)])
    host = HostContract.from_index(idx, host="aegis", brain=brain)
    return host, brain, seen


def _ok(host, **req):
    reply = host.handle({"version": 1, **req})
    assert reply["ok"], reply
    json.dumps(reply)
    return reply["result"]


def _deep_snapshot():
    node = {MARKER: MARKER}
    # Encoder C do json tolera ~milhares de niveis antes do
    # RecursionError; 10k estoura em CPython 3.11/3.12.
    for _ in range(max(10_000, sys.getrecursionlimit() * 10)):
        node = {"snapshot": node}
    return node


# (request, codigo exato esperado); marcador embutido p/ provar
# ausencia de eco onde a forma permite carrega-lo.
_CASES = [
    # op nao-texto (incl. nao-hashable []/{}: antes TypeError)
    ({"version": 1, "op": [MARKER]}, "unknown_op"),
    ({"version": 1, "op": {MARKER: 1}}, "unknown_op"),
    ({"version": 1, "op": 1}, "unknown_op"),
    ({"version": 1, "op": None}, "unknown_op"),
    ({"version": 1, "op": True}, "unknown_op"),
    # version nao-inteira (True/1.0 == 1 por igualdade) ou errada
    ({"version": True, "op": "state"}, "unsupported_version"),
    ({"version": 1.0, "op": "state"}, "unsupported_version"),
    ({"version": "1", "op": "state"}, "unsupported_version"),
    ({"version": None, "op": "state"}, "unsupported_version"),
    ({"version": 2, "op": "state"}, "unsupported_version"),
    # request nao-dict
    ([MARKER], "invalid_request"),
    (MARKER, "invalid_request"),
    (1, "invalid_request"),
    (None, "invalid_request"),
    # chave nao-texto
    ({"version": 1, "op": "state", 1: MARKER}, "invalid_request"),
    # snapshot aninhado alem do limite de recursao
    ({"version": 1, "op": "restore",
      "snapshot": _deep_snapshot()}, "invalid_request"),
]


@pytest.mark.parametrize(
    "req,code", _CASES,
    ids=[f"{i}-{code}" for i, (_, code) in enumerate(_CASES)])
def test_malformed_envelope_refused_without_state_change(
        req, code):
    host, brain, seen = _host()
    stats_before = _ok(host, op="cache_stats")
    state_before = _ok(host, op="state")

    reply = host.handle(req)  # nunca levanta

    assert reply["version"] == 1
    assert reply["ok"] is False
    assert reply["error"]["code"] == code
    json.dumps(reply)
    assert MARKER not in json.dumps(reply)  # sem eco
    # Estado intacto apos a recusa.
    assert _ok(host, op="cache_stats") == stats_before
    assert _ok(host, op="state") == state_before
    assert brain.outbound == []
    assert brain.pending == []
    assert seen == []  # nenhum braco chamado


def test_valid_envelope_still_accepted_default_ranking():
    host, brain, seen = _host()
    hits = _ok(host, op="search", query="peer offline")
    assert hits and hits[0]["open_id"] == "web--a1"
    assert brain.outbound == [] and brain.pending == []
    assert seen == []
