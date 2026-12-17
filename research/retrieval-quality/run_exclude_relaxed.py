"""Run the pre-registered synthetic exclude-before-relaxed gate.

Protocol and frozen gate: docs/EXCLUDE_BEFORE_RELAXED.md.
Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.exclude_relaxed import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
