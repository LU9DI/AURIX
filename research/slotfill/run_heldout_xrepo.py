"""Held-out round 8: new pool from another repository (AEGIS), no calibration.

The Aurix real-history pool was exhausted at round 7 (held-out 0/21), so
this round draws from LU9DI/AEGIS (origin/main daadc66), same protocol:
parent defective core extracted verbatim (docstrings removed, disclosed
minimal wrappers/scaffold), oracle from the fix semantics, corpus 50 real
Aurix Python files, 300-candidate budget, generator frozen before these
instances existed (``aurix/evaluation/slotfill.py`` SHA-256
716b18fd0c845f5b36b6038816c74ea575dabc1addd2b4767649296ff5b96888, the
in-scope ingredient-substitution stream of PR #51). NO generator, ranking
or budget change for this round, and no calibration on these cases.

Selection rule, declared before measuring (statistics only, no diff-shape
inspection): oldest-first non-merge commits of AEGIS; the first three
distinct commits having a production ``.py`` file (not tests/research)
whose diff deletes 1-2 lines and adds at most 9, taking that commit's
smallest-additions such file. That yields exactly:

- ``aegis-query-mask-6d00c6a``: ``src/anonlab/pir_rpc.py`` (9+/2-);
  admission checked only the query length, so a mask with trailing bits
  set burned a rate token / replay entry before ``answer()`` rejected
  it. The commit's ``validate_query_mask`` is scaffold verbatim without
  docstring; the defective length-check line is verbatim in a disclosed
  wrapper. The fix calls the validator and re-raises as the protocol
  error, so the oracle requires that error type.
- ``aegis-revoked-certify-f273c51``: ``src/anonlab/directory.py``
  (9+/2-, the deletions are docstring lines); certification never
  checked the revocation registry. Pure-addition guard, extracted as a
  ``pass`` placeholder following the round-7 precedent, registry names
  as disclosed wrapper parameters.
- ``aegis-onion-key-0f7008e``: ``src/anonlab/telescoping.py`` (5+/2-);
  the relay onion key was checked only for type/length, so a
  non-canonical X25519 alias evaded duplicate-key checks. The commit's
  ``_validate_public_key`` helper is scaffold verbatim without
  docstring; the defective check line is verbatim in a disclosed
  wrapper.

Disclosed overlap: all three are guard/validation hardening in one
security codebase, and two fixes route through an in-scope helper --
this round measures that pool, not general held-out defects. The fixed
lines live in AEGIS, not in the Aurix corpus, so per instance only the
generator module is excluded from the corpus.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from aurix import __version__
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import corpus_from_workspace, propose_slotfill_repair

INSTANCES: list[SkillInstance] = [
    SkillInstance(
        instance_id="aegis-query-mask-6d00c6a",
        module_name="aegis_query_mask_target",
        source=(
            "class PirRpcProtocolError(Exception):\n"
            "    pass\n\n\n"
            "class Reference:\n"
            "    def __init__(self, item_count):\n"
            "        self.item_count = item_count\n"
            "        self.query_bytes = (item_count + 7) // 8\n\n"
            "    def validate_query_mask(self, query_mask: bytes) -> None:\n"
            "        if not isinstance(query_mask, bytes) or len(query_mask) != self.query_bytes:\n"
            "            raise ValueError(f\"query mask must be exactly {self.query_bytes} bytes\")\n"
            "        remainder = self.item_count % 8\n"
            "        if remainder and query_mask[-1] & ~((1 << remainder) - 1):\n"
            "            raise ValueError(\"query mask sets bits beyond the database size\")\n\n\n"
            "def admit(reference, query):\n"
            "    if len(query) != reference.query_bytes:\n"
            "        raise PirRpcProtocolError(\"query has an invalid size\")\n"
            "    return True\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_query_mask_target import PirRpcProtocolError, Reference, admit\n\n"
            "def test_admit():\n"
            "    ref = Reference(10)\n"
            "    assert admit(ref, b'\\x03\\x03') is True\n"
            "    with pytest.raises(PirRpcProtocolError):\n"
            "        admit(ref, b'\\x00\\x04')\n"
            "    with pytest.raises(PirRpcProtocolError):\n"
            "        admit(ref, b'\\x00')\n"
        ),
    ),
    SkillInstance(
        instance_id="aegis-revoked-certify-f273c51",
        module_name="aegis_revoked_target",
        source=(
            "def certify(relay_id, revoked_relay_ids, issued):\n"
            "    pass\n"
            "    return issued.get(relay_id)\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_revoked_target import certify\n\n"
            "def test_certify():\n"
            "    issued = {'relay-a': (3, b'digest')}\n"
            "    assert certify('relay-a', {'relay-b'}, issued) == (3, b'digest')\n"
            "    assert certify('relay-c', {'relay-b'}, issued) is None\n"
            "    with pytest.raises(ValueError):\n"
            "        certify('relay-b', {'relay-b'}, issued)\n"
        ),
    ),
    SkillInstance(
        instance_id="aegis-onion-key-0f7008e",
        module_name="aegis_onion_key_target",
        source=(
            "PUBLIC_KEY_BYTES = 32\n"
            "_CURVE25519_PRIME = 2**255 - 19\n\n\n"
            "def _validate_public_key(key: bytes, label: str) -> None:\n"
            "    if not isinstance(key, bytes) or len(key) != PUBLIC_KEY_BYTES:\n"
            "        raise ValueError(f\"{label} must be exactly {PUBLIC_KEY_BYTES} bytes\")\n"
            "    if key[31] & 0x80 or int.from_bytes(key, \"little\") >= _CURVE25519_PRIME:\n"
            "        raise ValueError(f\"{label} is a non-canonical X25519 public key\")\n\n\n"
            "def validate_onion_key(onion_public_key):\n"
            "    if not isinstance(onion_public_key, bytes) or len(onion_public_key) != 32:\n"
            "        raise ValueError(\"relay onion public key must contain exactly 32 bytes\")\n"
            "    return True\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_onion_key_target import validate_onion_key\n\n"
            "def test_validate_onion_key():\n"
            "    assert validate_onion_key(b'\\x01' * 32) is True\n"
            "    with pytest.raises(ValueError):\n"
            "        validate_onion_key(bytes(31) + b'\\x80')\n"
            "    with pytest.raises(ValueError):\n"
            "        validate_onion_key(b'\\x01' * 31)\n"
            "    with pytest.raises(ValueError):\n"
            "        validate_onion_key('x' * 32)\n"
        ),
    ),
]


# Held-out round 9: the next distinct commit under the same declared
# selection rule (the fourth eligible AEGIS commit; the rule's pool is
# then exhausted). Added after the guard-statement form was declared
# from the round-7/8 missing-statement diagnosis, with no calibration
# on this case:
# - ``aegis-checkpoint-recursion-168aa72``: ``src/anonlab/pir_manifest.py``
#   (1+/1-); the checkpoint loader's except tuple missed RecursionError,
#   so deeply nested JSON escaped as a crash instead of ManifestError.
#   Except line verbatim in a disclosed wrapper (parser injected).
INSTANCES_R9: list[SkillInstance] = [
    SkillInstance(
        instance_id="aegis-checkpoint-recursion-168aa72",
        module_name="aegis_checkpoint_target",
        source=(
            "import json\n\n\n"
            "class ManifestError(Exception):\n"
            "    pass\n\n\n"
            "def load_checkpoint(parse):\n"
            "    try:\n"
            "        return parse()\n"
            "    except ManifestError:\n"
            "        raise\n"
            "    except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:\n"
            "        raise ManifestError(\"failed to load checkpoint\") from exc\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_checkpoint_target import ManifestError, load_checkpoint\n\n"
            "def test_load_checkpoint():\n"
            "    assert load_checkpoint(lambda: 'ok') == 'ok'\n"
            "    def boom(exc):\n"
            "        def parse():\n"
            "            raise exc\n"
            "        return parse\n"
            "    with pytest.raises(ManifestError):\n"
            "        load_checkpoint(boom(ValueError('bad')))\n"
            "    with pytest.raises(ManifestError):\n"
            "        load_checkpoint(boom(RecursionError('deep')))\n"
        ),
    ),
]



# Held-out round 10: relaxed selection rule declared before measuring
# (the r8 rule pool is exhausted): same AEGIS pool, oldest-first
# non-merge, first distinct commits not used in r8/r9 with a production
# .py file deleting 1-3 lines and adding at most 16, smallest-additions
# file per commit, first modified line of that file as the core. That
# yields exactly two:
# - ``aegis-duplicate-fields-d08a7a9``: pir_manifest.py (14+/3-); the
#   checkpoint payload line parsed JSON without a duplicate-field hook.
#   The commit's strict_object helper is scaffold verbatim.
# - ``aegis-identity-key-0544017``: telescoping.py (16+/2-); the relay
#   identity key was checked only for type/length (two-line core, same
#   disclosed limitation as r8 onion-key). The commit's
#   _validate_ed25519_public_key is scaffold verbatim without docstring.
INSTANCES_R10: list[SkillInstance] = [
    SkillInstance(
        instance_id="aegis-duplicate-fields-d08a7a9",
        module_name="aegis_duplicate_target",
        source=(
            "import json\n\n\n"
            "class ManifestError(Exception):\n"
            "    pass\n\n\n"
            "def strict_object(pairs):\n"
            "    result = {}\n"
            "    for key, value in pairs:\n"
            "        if key in result:\n"
            "            raise ManifestError(\"checkpoint contains duplicate fields\")\n"
            "        result[key] = value\n"
            "    return result\n\n\n"
            "def load_payload(raw):\n"
            "    payload = json.loads(raw.decode(\"ascii\"))\n"
            "    return payload\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_duplicate_target import ManifestError, load_payload\n\n"
            "def test_load_payload():\n"
            "    assert load_payload(b'{\"a\": 1}') == {'a': 1}\n"
            "    with pytest.raises(ManifestError):\n"
            "        load_payload(b'{\"a\": 1, \"a\": 2}')\n"
        ),
    ),
    SkillInstance(
        instance_id="aegis-identity-key-0544017",
        module_name="aegis_identity_target",
        source=(
            "IDENTITY_PUBLIC_KEY_BYTES = 32\n"
            "_ED25519_PRIME = 2**255 - 19\n"
            "_ED25519_D = -121665 * pow(121666, _ED25519_PRIME - 2, _ED25519_PRIME) % _ED25519_PRIME\n\n\n"
            "def _validate_ed25519_public_key(public_key: bytes, label: str) -> None:\n"
            "    if not isinstance(public_key, bytes) or len(public_key) != IDENTITY_PUBLIC_KEY_BYTES:\n"
            "        raise ValueError(f\"{label} must be exactly 32 bytes\")\n"
            "    prime = _ED25519_PRIME\n"
            "    sign = public_key[31] >> 7\n"
            "    y = int.from_bytes(public_key, \"little\") & ((1 << 255) - 1)\n"
            "    if y >= prime:\n"
            "        raise ValueError(f\"{label} is a non-canonical Ed25519 public key\")\n"
            "    denominator = (_ED25519_D * y * y + 1) % prime\n"
            "    if denominator == 0:\n"
            "        raise ValueError(f\"{label} is a non-canonical Ed25519 public key\")\n"
            "    xx = (y * y - 1) * pow(denominator, prime - 2, prime) % prime\n"
            "    x = pow(xx, (prime + 3) // 8, prime)\n"
            "    if (x * x - xx) % prime:\n"
            "        x = x * pow(2, (prime - 1) // 4, prime) % prime\n"
            "    if (x * x - xx) % prime:\n"
            "        raise ValueError(f\"{label} is a non-canonical Ed25519 public key\")\n"
            "    if x == 0 and sign:\n"
            "        raise ValueError(f\"{label} is a non-canonical Ed25519 public key\")\n"
            "    point = (x, y)\n"
            "    for _ in range(3):\n"
            "        px, py = point\n"
            "        t = _ED25519_D * px * px * py * py % prime\n"
            "        point = (\n"
            "            (2 * px * py) * pow(1 + t, prime - 2, prime) % prime,\n"
            "            (py * py + px * px) * pow(1 - t, prime - 2, prime) % prime,\n"
            "        )\n"
            "    if point == (0, 1):\n"
            "        raise ValueError(f\"{label} is a small-order Ed25519 public key\")\n\n\n"
            "def validate_identity_key(identity_public_key):\n"
            "    if not isinstance(identity_public_key, bytes) or len(identity_public_key) != 32:\n"
            "        raise ValueError(\"relay identity public key must contain exactly 32 bytes\")\n"
            "    return True\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_identity_target import validate_identity_key\n\n"
            "def test_validate_identity_key():\n"
            "    assert validate_identity_key(b'\\x58' + b'\\x66' * 31) is True\n"
            "    with pytest.raises(ValueError):\n"
            "        validate_identity_key(bytes(32))\n"
            "    with pytest.raises(ValueError):\n"
            "        validate_identity_key(b'\\x01' * 31)\n"
        ),
    ),
]



# Held-out round 11: next distinct commit under a further relaxed rule
# declared before measuring (deletions 1-3, additions at most 20, not
# used in r8-r10; exactly one): ``aegis-endpoint-alias-a13c7d4``,
# pir_rpc.py (19+/2-); endpoint distinctness compared raw host strings,
# so an aliased spelling of the same address passed as distinct. The
# commit's _canonical_endpoint_address is scaffold verbatim without
# docstring; first modified line is the core.
INSTANCES_R11: list[SkillInstance] = [
    SkillInstance(
        instance_id="aegis-endpoint-alias-a13c7d4",
        module_name="aegis_endpoint_target",
        source=(
            "import ipaddress\n"
            "from dataclasses import dataclass\n\n\n"
            "@dataclass\n"
            "class PirRpcEndpoint:\n"
            "    host: str\n"
            "    port: int\n\n\n"
            "def _canonical_endpoint_address(endpoint):\n"
            "    address = ipaddress.ip_address(endpoint.host)\n"
            "    mapped = getattr(address, \"ipv4_mapped\", None)\n"
            "    if mapped is not None:\n"
            "        address = mapped\n"
            "    return address.compressed, endpoint.port\n\n\n"
            "def check_distinct(a, b):\n"
            "    if (a.host, a.port) == (b.host, b.port):\n"
            "        raise ValueError(\"PIR endpoints must use distinct host/port pairs\")\n"
            "    return True\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_endpoint_target import PirRpcEndpoint, check_distinct\n\n"
            "def test_check_distinct():\n"
            "    a = PirRpcEndpoint('::1', 9000)\n"
            "    assert check_distinct(a, PirRpcEndpoint('::2', 9000)) is True\n"
            "    with pytest.raises(ValueError):\n"
            "        check_distinct(a, PirRpcEndpoint('::1', 9000))\n"
            "    with pytest.raises(ValueError):\n"
            "        check_distinct(a, PirRpcEndpoint('0:0:0:0:0:0:0:1', 9000))\n"
        ),
    ),
]

# Held-out round 12: rule further relaxed, declared before measuring
# (deletions 1-6, additions at most 40, oldest-first distinct non-merge
# not used in r8-r11; exactly one): ``aegis-remote-override-a1ed52e``,
# pir_rpc.py (15+/5-); the legacy allow_unverified_remote flag bypassed
# the fail-closed remote guard. The commit's _is_loopback_host is
# scaffold verbatim without docstring; defective guard line is core.
INSTANCES_R12: list[SkillInstance] = [
    SkillInstance(
        instance_id="aegis-remote-override-a1ed52e",
        module_name="aegis_remote_target",
        source=(
            "import ipaddress\n"
            "from dataclasses import dataclass\n\n\n"
            "@dataclass\n"
            "class PirRpcEndpoint:\n"
            "    host: str\n"
            "    port: int\n\n\n"
            "class PirRpcProtocolError(Exception):\n"
            "    pass\n\n\n"
            "def _is_loopback_host(host):\n"
            "    try:\n"
            "        return ipaddress.ip_address(host).is_loopback\n"
            "    except ValueError:\n"
            "        return False\n\n\n"
            "def check_remote(endpoints, allow_unverified_remote):\n"
            "    if any(not ipaddress.ip_address(endpoint.host).is_loopback for endpoint in endpoints) and not allow_unverified_remote:\n"
            "        raise PirRpcProtocolError(\"remote PIR disabled\")\n"
            "    return True\n"
        ),
        test_source=(
            "import pytest\n"
            "from aegis_remote_target import PirRpcEndpoint, PirRpcProtocolError, check_remote\n\n"
            "def test_check_remote():\n"
            "    local = [PirRpcEndpoint('127.0.0.1', 9000), PirRpcEndpoint('::1', 9001)]\n"
            "    assert check_remote(local, False) is True\n"
            "    remote = [PirRpcEndpoint('127.0.0.1', 9000), PirRpcEndpoint('203.0.113.7', 9001)]\n"
            "    with pytest.raises(PirRpcProtocolError):\n"
            "        check_remote(remote, False)\n"
            "    with pytest.raises(PirRpcProtocolError):\n"
            "        check_remote(remote, True)\n"
            "    named = [PirRpcEndpoint('127.0.0.1', 9000), PirRpcEndpoint('example.com', 9001)]\n"
            "    with pytest.raises(PirRpcProtocolError):\n"
            "        check_remote(named, True)\n"
        ),
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-limit", type=int, default=50)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--round", type=int, choices=(8, 9, 10, 11, 12), default=12)
    parser.add_argument("--only", default=None, help="instance_id substring filter")
    args = parser.parse_args()
    if not 1 <= args.corpus_limit <= 200:
        parser.error("--corpus-limit must be between 1 and 200")
    root = Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=args.corpus_limit, exclude=["aurix/evaluation/slotfill.py"]
    )
    results = []
    pool = {8: INSTANCES, 9: INSTANCES_R9, 10: INSTANCES_R10, 11: INSTANCES_R11, 12: INSTANCES_R12}[args.round]
    if args.only:
        pool = [i for i in pool if args.only in i.instance_id]
    for instance in pool:
        result = propose_slotfill_repair(instance, corpus, confirm=True)
        result = {k: v for k, v in result.items() if k != "proposal"}
        result["corpus_modules"] = len(corpus)
        results.append(result)
        print(
            result["instance_id"],
            result["status"],
            "tried",
            result["candidates_tried"],
            "composed",
            result["composed_candidates_tried"],
            result["proposal_kind"],
            result["proposal_line"],
        )
    report = {
        "protocol": "slotfill-heldout-xrepo-aegis-no-docstring-guide",
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus_limit": args.corpus_limit,
        "candidate_budget": 300,
        "round": args.round,
        "results": results,
        "limitations": [
            "Three AEGIS fix commits selected by a statistics-only rule "
            "declared before measuring; no generator/ranking/budget change "
            "and no calibration on them.",
            "All three are guard/validation hardening in one security "
            "codebase; this measures that pool, not general held-out defects.",
            "Oracle tests written from the fix semantics (known test-oracle "
            "setting, disclosed). A verified proposal is for review; "
            "nothing is applied.",
        ],
    }
    out = args.output or Path(__file__).with_name(
        {8: "results-heldout-xrepo-aegis-2026-12-12.json", 9: "results-heldout-r9-aegis-2026-12-12.json", 10: "results-heldout-r10-aegis-2026-12-12.json", 11: "results-heldout-r11-aegis-2026-12-12.json", 12: "results-heldout-r12-aegis-2026-12-12.json"}[args.round]
    )
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
