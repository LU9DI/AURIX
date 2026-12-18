"""Run the pre-registered synthetic numeric-equivalence gate.

Protocol and frozen gate: docs/NUMERIC_EQUIVALENCE.md. Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.numeric_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
