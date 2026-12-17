"""Run the pre-registered synthetic phrase-rerank gate.

Protocol and frozen gate: docs/PHRASE_RERANK.md.  Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.phrase import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
