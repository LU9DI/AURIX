"""Run the pre-registered quorum shadow (SQuAD slice 2) once.

Downloads the official SQuAD v1.1 dev JSON (CC BY-SA 4.0) unless
--path points at a local copy; records SHA-256/bytes of the exact
file measured and refuses a hash different from the one recorded
by #173.  Protocol/gate: docs/QUORUM_SHADOW_SQUAD_SLICE2.md.
Shadow only: the default search is never changed or promoted.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aurix.evaluation.quorum_shadow import (
    SQUAD_DEV, evaluate_quorum_shadow)

_MAX_BYTES = 32_000_000
_EXPECTED_SHA256 = (
    "95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", help="local dev-v1.1.json copy")
    parser.add_argument("--slice", type=int, default=2)
    args = parser.parse_args()
    if args.path:
        raw = Path(args.path).read_bytes()
    else:
        with urllib.request.urlopen(  # noqa: S310 - official URL
                SQUAD_DEV["source_url"], timeout=60) as response:
            raw = response.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES:
        raise SystemExit("corpus file exceeds 32 MB cap")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != _EXPECTED_SHA256:
        raise SystemExit(
            f"corpus SHA-256 {digest} != pre-registered "
            f"{_EXPECTED_SHA256}; refusing to measure")
    result = evaluate_quorum_shadow(json.loads(raw.decode("utf-8")),
                               slice_index=args.slice)
    result["corpus"] = {**SQUAD_DEV, "archive_bytes": len(raw),
                        "archive_sha256": digest}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
