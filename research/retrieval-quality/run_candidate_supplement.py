"""Run the pre-registered synthetic candidate-supplement gate.

Protocol and frozen gate: docs/CANDIDATE_SUPPLEMENT.md.
Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.candidate_supplement import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
