"""Run the pre-registered synthetic quorum-fallback gate.

Protocol and frozen gate: docs/QUORUM_FALLBACK.md.  Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.quorum_search import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
