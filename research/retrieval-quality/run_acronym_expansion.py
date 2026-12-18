"""Run the pre-registered synthetic acronym-expansion gate.

Protocol and frozen gate: docs/ACRONYM_EXPANSION.md. Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.acronym_expansion import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
