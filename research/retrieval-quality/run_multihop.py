"""Run the pre-registered synthetic multi-hop gate; print JSON.

Protocol and frozen gate: docs/MULTIHOP_EXPANSION.md.
"""

from __future__ import annotations

import json

from aurix.evaluation.multihop import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
