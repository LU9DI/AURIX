"""Run the pre-registered synthetic typo-correction gate.

Protocol and frozen gate: docs/TYPO_CORRECTION.md.  Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.typo import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
