"""Run quorum diagnosis on fixed dev slices 2+3 (spent).

Slice 4 untouched. Downloads official SQuAD v1.1 dev unless --path;
refuses hash mismatch.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aurix.evaluation.quorum_diagnosis import (  # noqa: E402
    classify_fired_records,
    evaluate_relaxed_margin_dev,
)
from aurix.evaluation.quorum_shadow import SQUAD_DEV  # noqa: E402

_MAX = 32_000_000
_SHA = "95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path")
    args = parser.parse_args()
    if args.path:
        raw = Path(args.path).read_bytes()
    else:
        with urllib.request.urlopen(  # noqa: S310 - official URL
                SQUAD_DEV["source_url"], timeout=60) as response:
            raw = response.read(_MAX + 1)
    if len(raw) > _MAX:
        raise SystemExit("corpus exceeds cap")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != _SHA:
        raise SystemExit(f"SHA mismatch {digest}")
    here = Path(__file__).parent
    records = []
    for name in ("audit-quorum-shadow-squad-slice2-fired35-2026-12-18.json",
                 "results-quorum-shadow-squad-slice3-2026-12-18.json"):
        records += json.loads((here / name).read_text())["fired_records"]
    result = evaluate_relaxed_margin_dev(json.loads(raw.decode()))
    result["diagnosis_196_197"] = classify_fired_records(records)
    result["corpus"] = {**SQUAD_DEV, "archive_bytes": len(raw),
                        "archive_sha256": digest}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
