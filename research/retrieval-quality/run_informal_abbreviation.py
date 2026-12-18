"""Run the pre-registered synthetic informal-abbreviation gate.

Protocol and frozen gate: docs/INFORMAL_ABBREVIATION.md.
Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.informal_abbreviation import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
