"""Run the pre-registered AZTI-20 stopword shadow proof once.

Downloads the official SQuAD v1.1 dev JSON (CC BY-SA 4.0) unless
--path points at a local copy; records SHA-256/bytes of the exact
file measured.  Protocol/gate: docs/STOPWORD_SHADOW_AZTI20.md.
Shadow only: the default search is never changed or promoted.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aurix.evaluation.stopword_shadow import SQUAD_DEV, evaluate_shadow

_MAX_BYTES = 32_000_000


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", help="local dev-v1.1.json copy")
    args = parser.parse_args()
    if args.path:
        raw = Path(args.path).read_bytes()
    else:
        with urllib.request.urlopen(  # noqa: S310 - official URL
                SQUAD_DEV["source_url"], timeout=60) as response:
            raw = response.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES:
        raise SystemExit("corpus file exceeds 32 MB cap")
    result = evaluate_shadow(json.loads(raw.decode("utf-8")))
    result["corpus"] = {**SQUAD_DEV, "archive_bytes": len(raw),
                        "archive_sha256":
                        hashlib.sha256(raw).hexdigest()}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
